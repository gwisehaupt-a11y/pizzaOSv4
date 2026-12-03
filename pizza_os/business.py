"""Local operational transactions and reporting. No external side effects."""
from datetime import date, datetime, time, timedelta
from math import isfinite
from collections import defaultdict
from sqlalchemy import ForeignKey, Float, String, DateTime, Integer, Date
from sqlalchemy.orm import Mapped, mapped_column
from .db import *
from .policies import ReceiptDate, SupplierPolicy
from .units import convert
from .ontology import configuration_requirements

class MenuPrice(Base):
    __tablename__='menu_prices'
    configuration_id: Mapped[int]=mapped_column(ForeignKey('menu_configurations.id'),primary_key=True)
    price: Mapped[float]=mapped_column(Float)
class SaleRevenue(Base):
    __tablename__='sale_revenue'
    order_id: Mapped[int]=mapped_column(ForeignKey('sales_orders.id'),primary_key=True)
    revenue: Mapped[float]=mapped_column(Float)
class LineReceipt(Base):
    __tablename__='line_receipts'
    line_id: Mapped[int]=mapped_column(ForeignKey('purchase_order_lines.id'),primary_key=True)
    packs: Mapped[int]=mapped_column(Integer,default=0)
class OrderAudit(Base):
    __tablename__='order_audit'
    id: Mapped[int]=mapped_column(primary_key=True)
    purchase_order_id: Mapped[int]=mapped_column(Integer)
    action: Mapped[str]=mapped_column(String)
    at: Mapped[datetime]=mapped_column(DateTime,default=datetime.now)
    actor: Mapped[str]=mapped_column(String,default='Local operator')


def audit(s,p,action): s.add(OrderAudit(purchase_order_id=p.id,action=action))
def received(s,line):
    x=s.get(LineReceipt,line.id); return x.packs if x else 0

def create_po(s,sid,arrival,lines):
    if arrival<date.today() or not lines: raise ValueError('Choose a future delivery date and at least one ingredient.')
    p=PurchaseOrder(supplier_id=sid,status='draft'); s.add(p); s.flush()
    for iid,packs in lines.items():
        link=s.query(SupplierIngredient).filter_by(supplier_id=sid,ingredient_id=iid).one_or_none()
        if not link or int(packs)!=packs or packs<link.minimum_packs: raise ValueError('Invalid supplier offer or minimum pack quantity.')
        s.add(PurchaseOrderLine(purchase_order_id=p.id,ingredient_id=iid,packs=int(packs),pack_size=link.pack_size,pack_unit=link.pack_unit,unit_cost=link.unit_cost))
    s.add(ReceiptDate(purchase_order_id=p.id,arrival=arrival)); audit(s,p,'Draft created'); s.commit(); return p.id

def change_status(s,p,status):
    allowed={'draft':['approved','cancelled'],'approved':['submitted','cancelled'],'submitted':['confirmed','cancelled'],'confirmed':['cancelled']}
    if status not in allowed.get(p.status,[]): raise ValueError('Invalid status transition.')
    if status=='cancelled' and any(received(s,l)>0 for l in p.lines): raise ValueError('Cannot cancel an order with received stock.')
    if status in ('approved','submitted'):
        minimum=s.get(SupplierPolicy,p.supplier_id)
        if minimum and sum(l.packs*l.unit_cost for l in p.lines)<minimum.minimum_order: raise ValueError('Order is below supplier minimum.')
        rd=s.get(ReceiptDate,p.id)
        if not rd or rd.arrival<date.today(): raise ValueError('Set a valid delivery date first.')
    p.status=status; audit(s,p,status); s.commit()

def receive_po(s,p,quantities,expiry=None):
    if p.status not in ('submitted','confirmed'): raise ValueError('Only submitted or confirmed orders can be received.')
    if not any(quantities.values()): raise ValueError('Enter at least one received pack.')
    for l in p.lines:
        n=quantities.get(l.id,0); old=received(s,l)
        if int(n)!=n or n<0 or n>l.packs-old: raise ValueError('Receipt exceeds outstanding quantity.')
        if not n: continue
        qty=convert(n*l.pack_size,l.pack_unit,l.ingredient.base_unit)
        lot=InventoryLot(ingredient_id=l.ingredient_id,lot_code=f'PO-{p.id}-{l.id}-{old+n}',quantity_received=qty,unit=l.ingredient.base_unit,expires_on=datetime.combine(expiry,time.min) if expiry else None)
        s.add(lot); s.flush(); s.add(InventoryTransaction(ingredient_id=l.ingredient_id,lot_id=lot.id,event_type='receipt',quantity_delta=qty,reference=f'PO #{p.id}'))
        s.merge(LineReceipt(line_id=l.id,packs=old+n))
    s.flush()
    if all(received(s,l)==l.packs for l in p.lines): p.status='received'
    audit(s,p,'Stock received'); s.commit()

def import_sales(s,rows):
    """One row per external line ID, no inventory posting: physical counts are independent."""
    count=0; skipped=0
    for r in rows:
        external=str(r['external_id']).strip(); code=str(r['configuration_code']).strip(); sold=datetime.fromisoformat(str(r['sold_at'])); qty=float(r['quantity']); rev=float(r['net_revenue'])
        if sold.tzinfo: sold=sold.replace(tzinfo=None)
        if not external or len(external)>50 or not isfinite(qty) or qty<=0 or int(qty)!=qty or not isfinite(rev) or rev<0 or sold>datetime.now(): raise ValueError('Invalid sales row: '+external)
        if s.query(SalesOrder).filter_by(external_id=external).first(): skipped+=1; continue
        cfg=s.query(MenuConfiguration).filter_by(code=code).one_or_none()
        if not cfg: raise ValueError('Unknown menu configuration: '+code)
        order=SalesOrder(external_id=external,sold_at=sold,channel='POS import');s.add(order);s.flush();s.add(SalesLine(sales_order_id=order.id,configuration_id=cfg.id,quantity=int(qty)));s.add(SaleRevenue(order_id=order.id,revenue=rev));count+=1
    s.commit();return count,skipped

def cost_basis(s):
    costs={}
    for l in s.query(SupplierIngredient).all():
        try:
            cost=l.unit_cost/convert(l.pack_size,l.pack_unit,l.ingredient.base_unit)
            costs[l.ingredient_id]=min(costs.get(l.ingredient_id,float('inf')),cost)
        except (ValueError,ZeroDivisionError): pass
    return costs

def menu_profit(s):
    costs=cost_basis(s); rows=[]
    for cfg in s.query(MenuConfiguration).all():
        req=configuration_requirements(cfg,1); missing=[i for i,q in req.items() if q and i not in costs]; c=sum(q*costs.get(i,0) for i,q in req.items()) if req and not missing else None
        p=s.get(MenuPrice,cfg.id); price=p.price if p else None
        rows.append({'Menu item':cfg.menu_item.name+' / '+cfg.name,'Price':price,'Food cost':c,'Contribution':price-c if price is not None and c is not None else None,'Margin %':100*(price-c)/price if price and c is not None else None})
    return rows

def usage_report(s,start,end):
    lower=datetime.combine(start,time.min); upper=datetime.combine(end+timedelta(days=1),time.min); theory=defaultdict(float); actual=defaultdict(float); waste=defaultdict(float); counted=set(); costs=cost_basis(s)
    for l in s.query(SalesLine).join(SalesOrder).filter(SalesOrder.sold_at>=lower,SalesOrder.sold_at<upper):
        mods=[(m.modifier,m.quantity) for m in l.modifiers]
        for iid,q in configuration_requirements(l.configuration,l.quantity,mods).items(): theory[iid]+=q
    for tx in s.query(InventoryTransaction).filter(InventoryTransaction.occurred_at>=lower,InventoryTransaction.occurred_at<upper):
        if tx.event_type=='sale_consumption': actual[tx.ingredient_id]-=tx.quantity_delta; counted.add(tx.ingredient_id)
        if tx.event_type=='waste': waste[tx.ingredient_id]-=tx.quantity_delta
    return [{'Ingredient':i.name,'Unit':i.base_unit,'Theoretical usage':theory[i.id],'Recorded usage':actual[i.id]+waste[i.id] if i.id in counted else None,'Recorded waste':waste[i.id],'Usage variance':actual[i.id]+waste[i.id]-theory[i.id] if i.id in counted else None,'Variance at current cost':(actual[i.id]+waste[i.id]-theory[i.id])*costs[i.id] if i.id in counted and i.id in costs else None} for i in s.query(Ingredient)]
