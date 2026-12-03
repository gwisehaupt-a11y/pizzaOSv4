"""Calendar-aware, consolidated replenishment. Advisory, deterministic heuristic."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from math import ceil, isfinite
from .db import Ingredient, SupplierIngredient, PurchaseOrder, PurchaseOrderLine
from .policies import SupplierPolicy, IngredientPolicy, ReceiptDate
from .forecast import build_forecast
from .agents import ConsumptionAgent
from .inventory import inventory_on_hand
from .units import convert
from .business import received


def coverage_risk(balances, safety):
    for label, threshold in [('Projected stockout', 0.), ('Below safety stock', safety)]:
        affected=[(d,b) for d,b in balances if b<threshold-1e-8]
        if affected: return label, affected[0][0], min(b for _,b in affected)
    return 'Ready to order', None, None


def plan(session,start,days,safety_fraction=1.,target_days=4,now=None):
    now=now or datetime.now(); today=now.date()
    if start!=today or not 1<=days<=90: raise ValueError('Plan must start today and cover 1–90 days.')
    dates=[today+timedelta(days=j) for j in range(days)]
    # Extra forecast days prevent the end of the display horizon from truncating order coverage.
    rows,_,_=build_forecast(session,today,days+60)
    by_day=defaultdict(dict)
    for r in rows: by_day[r['date']][r['configuration_id']]=r['forecast']
    consumption={d:ConsumptionAgent().run(session,v) for d,v in by_day.items()}
    balances=inventory_on_hand(session); confirmed=defaultdict(lambda:defaultdict(float)); notes=defaultdict(list)
    for line in session.query(PurchaseOrderLine).join(PurchaseOrder).filter(PurchaseOrder.status.in_(['submitted','confirmed'])).all():
        rd=session.get(ReceiptDate,line.purchase_order_id)
        if rd and rd.arrival>=today:
            try: confirmed[line.ingredient_id][(rd.arrival-today).days]+=convert((line.packs-received(session,line))*line.pack_size,line.pack_unit,line.ingredient.base_unit)
            except ValueError as e: notes[line.ingredient_id].append(str(e))
        else: notes[line.ingredient_id].append(f'PO #{line.purchase_order_id}: missing or overdue delivery date; verify before buying.')
    orders=[]; projections=[]; summary=[]; actions=[]
    for ing in session.query(Ingredient).all():
        ip=session.get(IngredientPolicy,ing.id)
        sd=ip.safety_days if ip else safety_fraction; td=ip.target_days if ip else target_days
        cap=min(ip.max_days,ip.shelf_days) if ip else 7
        td=min(td,cap); mode=ip.mode if ip else 'Periodic review'
        demand=[max(0.,consumption.get(today+timedelta(days=j),{}).get(ing.id,0.)) for j in range(days+60)]
        safety=sum(demand[:14])/14*sd; opening=balances.get(ing.id,0.); projected=opening; raw=opening
        options=[]; receipts=defaultdict(float)
        for link in session.query(SupplierIngredient).filter_by(ingredient_id=ing.id):
            try:
                pack=convert(link.pack_size,link.pack_unit,ing.base_unit)
                if not isfinite(pack) or pack<=0 or link.minimum_packs<1 or link.lead_time_days<0 or link.unit_cost<0: raise ValueError('Invalid supplier terms')
                sp=session.get(SupplierPolicy,link.supplier_id)
                weekdays=set(map(int,sp.weekdays.split(','))) if sp else {1,4}
                cutoff=sp.cutoff_hour if sp else 14
                # Order must be placed before cutoff on its order date. No same-day delivery after cutoff.
                earliest_order=1 if now.hour>=cutoff else 0
                arrivals=[j for j in range(days+15) if (today+timedelta(days=j)).weekday() in weekdays and j>=earliest_order+link.lead_time_days]
                if arrivals: options.append((link,pack,arrivals,sp.minimum_order if sp else 0.,cutoff))
            except ValueError as e: notes[ing.id].append(f'{link.supplier.name}: {e}')
        # Plan against a single dated ledger. Every receipt is counted exactly once.
        def trajectory():
            bal=opening; values=[]
            for k,u in enumerate(demand):
                bal+=confirmed[ing.id][k]+receipts[k]-u
                values.append(bal)
            return values
        cursor=0
        while cursor<days and options:
            baseline=trajectory()
            need=next((k for k in range(cursor,days) if baseline[k]<safety-1e-8),None)
            if need is None: break
            candidates=[]
            for link,pack,arrivals,minimum,cutoff in options:
                available=[a for a in arrivals if cursor<=a<days]
                if not available: continue
                feasible=[a for a in available if a<=need]
                arrival=max(feasible) if feasible else min(available)
                next_delivery=next((a for a in arrivals if a>arrival),arrival+td)
                coverage=max(1,min(cap,max(td,next_delivery-arrival) if mode=='Periodic review' else td))
                last=arrival+coverage-1
                # Order enough to cover every daily deficit through the coverage window,
                # after netting all dated supply, not just the final day's balance.
                net=max(0.,safety-min(baseline[arrival:last+1]))
                if net<=1e-8: continue
                packs=max(link.minimum_packs,ceil(net/pack-1e-10)); cost=packs*link.unit_cost
                preferred=ip is not None and ip.preferred_supplier_id==link.supplier_id
                pre=baseline[cursor:arrival]
                shortage_days=sum(v< -1e-8 for v in pre)
                shortage_amount=sum(max(0.,-v) for v in pre)
                buffer_days=sum(v<safety-1e-8 for v in pre)
                candidates.append(((shortage_days,shortage_amount,buffer_days,not preferred,cost,-arrival,link.id),link,pack,arrival,packs,minimum,cutoff,coverage,net))
            if not candidates:
                cursor=need+1; continue
            _,link,pack,a,packs,minimum,cutoff,coverage,net=min(candidates,key=lambda x:x[0]); qty=packs*pack
            last=a+coverage-1
            limiting=min(range(a,last+1),key=lambda k:baseline[k])
            trace={'Opening on hand':opening,'Dated inbound through need':sum(confirmed[ing.id][k] for k in range(limiting+1)), 'Earlier suggested receipts through need':sum(receipts[k] for k in range(limiting+1)), 'Forecast usage through need':sum(demand[:limiting+1]), 'Safety stock target':safety,'Net requirement':net,'Requirement date':today+timedelta(days=limiting)}
            receipts[a]+=qty
            orders.append({'Ingredient ID':ing.id,'Ingredient':ing.name,'Supplier ID':link.supplier_id,'Supplier':link.supplier.name,'Order date':dates[a]-timedelta(days=link.lead_time_days),'Receive date':dates[a],'Packs':packs,'Order quantity':packs*link.pack_size,'Pack unit':link.pack_unit,'Quantity (base)':qty,'Base unit':ing.base_unit,'Cost ($)':round(packs*link.unit_cost,2),'Minimum order ($)':minimum,'Cutoff':f'{cutoff:02d}:00','Status':'Ready to order','Risk date':None,'Assessment start':today+timedelta(days=cursor),'Lowest pre-delivery balance':None,'Coverage days':coverage,**trace})
            if qty>net+1e-8 and qty>sum(demand[a:a+cap]): notes[ing.id].append('Pack size or minimum may exceed coverage/shelf-life target; review quantity.')
            cursor=a+1
        final=trajectory()
        for j,d in enumerate(dates):
            raw+=confirmed[ing.id][j]-demand[j]
            projections.append({'Ingredient ID':ing.id,'Ingredient':ing.name,'Date':d,'Opening stock':opening if j==0 else final[j-1],'Demand':demand[j],'Suggested receipts':receipts[j],'Confirmed receipts':confirmed[ing.id][j],'Without purchases':raw,'With purchases':final[j],'Safety stock':safety,'Unit':ing.base_unit})
        projected=final[days-1]
        p=[r for r in projections if r['Ingredient ID']==ing.id]
        # Reassess after all suggested receipts have been scheduled; later planning
        # iterations can remove an earlier projected shortfall.
        for o in orders:
            if o['Ingredient ID']!=ing.id: continue
            risk,rd,low=coverage_risk([(r['Date'],r['With purchases']) for r in p if o['Assessment start']<=r['Date']<o['Receive date']],safety)
            o.update({'Status':risk,'Risk date':rd,'Lowest pre-delivery balance':round(low,2) if low is not None else None})
            del o['Assessment start']
        residual=next((r['Date'] for r in p if r['With purchases']< -1e-8),None)
        breach=next((r['Date'] for r in p if r['With purchases']<safety-1e-8),None)
        if residual: notes[ing.id].append(f'Shortage on {residual}; expedite, source alternative or adjust demand.')
        elif breach: notes[ing.id].append(f'Below safety stock on {breach}; review delivery timing.')
        if not options and sum(demand[:days])>0: notes[ing.id].append('No valid supplier delivery available; add or update supplier terms.')
        if notes[ing.id]: actions.append({'Ingredient':ing.name,'Status':'Action required','Recommended action':' '.join(dict.fromkeys(notes[ing.id]))})
        summary.append({'Ingredient ID':ing.id,'Ingredient':ing.name,'On hand':opening,'Dated inbound':sum(confirmed[ing.id][j] for j in range(days)),'Suggested receipts':sum(receipts[j] for j in range(days)),'Forecast usage':sum(demand[:days]),'Safety stock':safety,'First stockout with purchases':residual,'Ending stock with purchases':projected,'Unit':ing.base_unit})
    # Combine individual lines that share supplier and delivery date. Never silently inflate orders to meet dollar minimum.
    grouped={}
    for o in orders:
        key=(o['Supplier ID'],o['Receive date']); g=grouped.setdefault(key,{'Supplier':o['Supplier'],'Order date':o['Order date'],'Receive date':o['Receive date'],'Cost ($)':0.,'Minimum order ($)':o['Minimum order ($)'],'Lines':[]})
        g['Order date']=min(g['Order date'],o['Order date']); g['Cost ($)']+=o['Cost ($)']; g['Lines'].append(o)
    for g in grouped.values():
        g['Cost ($)']=round(g['Cost ($)'],2); short=max(0,g['Minimum order ($)']-g['Cost ($)']); g['Status']=f'Below minimum by ${short:,.2f} – consolidate or contact supplier' if short>0 else 'Ready for review'

    return {'daily':projections,'orders':orders,'groups':sorted(grouped.values(),key=lambda g:(g['Order date'],g['Supplier'])),'actions':actions,'summary':summary,'forecast_units':sum(r['forecast'] for r in rows if r['date'] in dates)}
