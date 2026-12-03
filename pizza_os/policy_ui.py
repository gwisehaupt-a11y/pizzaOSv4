import streamlit as st
from datetime import date
from .db import PurchaseOrder, Supplier
from .policies import SupplierPolicy, IngredientPolicy, ReceiptDate

WEEK=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']

def supplier_policy_ui(s,suppliers):
    if not suppliers: return
    sid=st.selectbox('Supplier delivery schedule',[x.id for x in suppliers],format_func=lambda k:next(x.name for x in suppliers if x.id==k))
    p=s.get(SupplierPolicy,sid)
    with st.form(f'supplier_policy_{sid}'):
        days=st.multiselect('Delivery days',WEEK,default=[WEEK[int(k)] for k in p.weekdays.split(',')] if p else ['Tuesday','Friday'])
        cutoff=st.number_input('Order cutoff hour (local, 24-hour clock)',0,23,p.cutoff_hour if p else 14)
        minimum=st.number_input('Minimum total supplier order ($)',min_value=0.,value=p.minimum_order if p else 0.)
        if st.form_submit_button('Save delivery schedule'):
            if not days: st.error('Select at least one delivery day.')
            else:
                s.merge(SupplierPolicy(supplier_id=sid,weekdays=','.join(str(WEEK.index(d)) for d in days),cutoff_hour=cutoff,minimum_order=minimum)); s.commit(); st.rerun()
    st.caption('Default schedule is Tuesday and Friday with a 2 PM cutoff. Confirm actual supplier terms before using recommendations.')

def ingredient_policy_ui(s,ingredients,suppliers):
    if not ingredients:return
    iid=st.selectbox('Ingredient replenishment policy',[x.id for x in ingredients],format_func=lambda k:next(x.name for x in ingredients if x.id==k))
    p=s.get(IngredientPolicy,iid)
    with st.form(f'ingredient_policy_{iid}'):
        safety=st.number_input('Safety stock (days of average demand)',0.,14.,p.safety_days if p else 1.)
        target=st.number_input('Target coverage (days)',1,30,p.target_days if p else 4)
        maximum=st.number_input('Maximum coverage (days)',1,30,p.max_days if p else 7)
        shelf=st.number_input('Shelf-life planning limit (days)',1,365,p.shelf_days if p else 14)
        ids=[None]+[x.id for x in suppliers]; preferred=st.selectbox('Preferred supplier',ids,index=ids.index(p.preferred_supplier_id) if p and p.preferred_supplier_id in ids else 0,format_func=lambda k:'No preference' if k is None else next(x.name for x in suppliers if x.id==k))
        modes=['Periodic review','Min/max']; mode=st.selectbox('Replenishment policy',modes,index=modes.index(p.mode) if p else 0)
        if st.form_submit_button('Save replenishment policy'):
            if target>min(maximum,shelf) or safety>target: st.error('Safety must not exceed target; target must not exceed maximum or shelf life.')
            else:
                s.merge(IngredientPolicy(ingredient_id=iid,safety_days=safety,target_days=target,max_days=maximum,shelf_days=shelf,preferred_supplier_id=preferred,mode=mode));s.commit();st.rerun()
    st.caption('Shelf life limits planned coverage; actual lot expiration is not modeled. Pack minimums may exceed coverage limits.')

def inbound_ui(s):
    pos=s.query(PurchaseOrder).filter(PurchaseOrder.status.in_(['submitted','confirmed'])).all()
    if not pos: st.caption('No submitted or confirmed purchase orders in the database.');return
    pid=st.selectbox('Existing purchase order',[p.id for p in pos],format_func=lambda k:f'PO #{k}')
    rd=s.get(ReceiptDate,pid)
    with st.form(f'inbound_{pid}'):
        arrival=st.date_input('Expected delivery date',max(date.today(),rd.arrival) if rd else date.today(),min_value=date.today())
        if st.form_submit_button('Save expected delivery'):
            s.merge(ReceiptDate(purchase_order_id=pid,arrival=arrival));s.commit();st.rerun()
