"""Record external purchasing decisions; never transmit orders."""
from datetime import date
from math import isfinite
from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base, PurchaseOrder, PurchaseOrderLine, SupplierIngredient
from .business import received, audit
from .policies import ReceiptDate, SupplierPolicy

class ExternalOrderReference(Base):
    __tablename__='external_order_references'
    purchase_order_id: Mapped[int]=mapped_column(ForeignKey('purchase_orders.id'),primary_key=True)
    reference: Mapped[str]=mapped_column(String(200),default='')


def consolidated_lines(group):
    lines={}
    for row in group['Lines']:
        iid=row['Ingredient ID']
        if iid not in lines: lines[iid]=dict(row)
        else:
            for k in ('Packs','Order quantity','Quantity (base)','Cost ($)'):
                lines[iid][k]+=row[k]
            rank={'Ready to order':0,'Below safety stock':1,'Projected stockout':2}
            old=lines[iid]
            if rank.get(row.get('Status'),0)>rank.get(old.get('Status'),0) or (row.get('Risk date') and row.get('Status')==old.get('Status') and (not old.get('Risk date') or row['Risk date']<old['Risk date'])):
                for k in ('Status','Risk date','Lowest pre-delivery balance'): old[k]=row.get(k)
    return list(lines.values())


def mark_placed(s, group, quantities=None, arrival=None, reference='', acknowledge=False):
    arrival=arrival or group['Receive date']
    if arrival<date.today(): raise ValueError('Choose today or a future expected delivery date.')
    if len(reference)>200: raise ValueError('Reference must be 200 characters or fewer.')
    sid=group['Lines'][0]['Supplier ID']; validated=[]
    for row in consolidated_lines(group):
        iid=row['Ingredient ID']; packs=(quantities or {}).get(iid,row['Packs'])
        if not isfinite(packs) or packs<0 or int(packs)!=packs: raise ValueError('Enter whole, nonnegative pack quantities.')
        if not packs: continue
        offer=s.query(SupplierIngredient).filter_by(supplier_id=sid,ingredient_id=iid).one_or_none()
        if not offer or offer.pack_size<=0 or offer.unit_cost<0: raise ValueError('Supplier offer is unavailable or invalid.')
        if packs<offer.minimum_packs and not acknowledge: raise ValueError('Quantity below supplier minimum; confirm the supplier accepted the exception.')
        validated.append((offer,int(packs)))
    if not validated: raise ValueError('Include at least one ingredient.')
    minimum=s.get(SupplierPolicy,sid)
    if minimum and sum(o.unit_cost*n for o,n in validated)<minimum.minimum_order and not acknowledge: raise ValueError('Order below supplier minimum; confirm the supplier accepted the exception.')
    if reference.strip() and s.query(ExternalOrderReference).join(PurchaseOrder).filter(PurchaseOrder.supplier_id==sid,ExternalOrderReference.reference==reference.strip(),PurchaseOrder.status!='cancelled').first(): raise ValueError('This supplier order reference is already recorded.')
    p=PurchaseOrder(supplier_id=sid,status='submitted'); s.add(p); s.flush()
    for o,n in validated:
        s.add(PurchaseOrderLine(purchase_order_id=p.id,ingredient_id=o.ingredient_id,packs=n,pack_size=o.pack_size,pack_unit=o.pack_unit,unit_cost=o.unit_cost))
    s.add(ReceiptDate(purchase_order_id=p.id,arrival=arrival))
    s.add(ExternalOrderReference(purchase_order_id=p.id,reference=reference.strip()))
    audit(s,p,'Recorded external order'+ ('; supplier minimum exception acknowledged' if acknowledge else '')); s.commit(); return p.id


def placed_orders(s, today=None):
    today=today or date.today(); on_time=[]; overdue=[]
    for p in s.query(PurchaseOrder).filter(PurchaseOrder.status.in_(['submitted','confirmed'])).order_by(PurchaseOrder.id.desc()):
        if not any(received(s,l)<l.packs for l in p.lines): continue
        rd=s.get(ReceiptDate,p.id)
        (overdue if not rd or rd.arrival<today else on_time).append(p)
    def sort_key(p):
        rd=s.get(ReceiptDate,p.id); return (rd.arrival if rd else date.min,p.id)
    return sorted(on_time,key=sort_key),sorted(overdue,key=sort_key)


def cancel_remaining(s,p):
    if p.status not in ('submitted','confirmed'): raise ValueError('Order is not open.')
    p.status='cancelled'; audit(s,p,'Outstanding balance cancelled; previous receipts retained'); s.commit()
