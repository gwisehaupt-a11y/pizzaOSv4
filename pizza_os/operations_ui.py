"""Single operational decision workspace."""
from datetime import date
import altair as alt
import pandas as pd
import streamlit as st
from .supply_plan import plan
from .ui import render_page_hero
from .order_tracking import mark_placed, placed_orders, consolidated_lines, ExternalOrderReference, cancel_remaining
from .business import received, receive_po, audit
from .db import Supplier, PurchaseOrder
from .policies import ReceiptDate


def _inventory_chart(df: pd.DataFrame, unit: str):
    base = alt.Chart(df).encode(x=alt.X('Date:T', title='Date'))

    projected = base.mark_line(point=False, strokeWidth=4, color='#d62828').encode(
        y=alt.Y('Projected inventory:Q', title=f'Inventory ({unit})')
    )
    safety = base.mark_line(strokeDash=[8, 6], strokeWidth=2, color='#fcbf49').encode(
        y='Safety stock:Q'
    )
    receipts = base.transform_filter(alt.datum['Suggested receipts'] > 0).mark_circle(
        color='#2a9d8f', size=120, opacity=0.95
    ).encode(
        y='Projected inventory:Q',
        tooltip=['Date:T', 'Demand:Q', 'Suggested receipts:Q', 'Projected inventory:Q', 'Safety stock:Q']
    )
    confirmed = base.transform_filter(alt.datum['Confirmed receipts'] > 0).mark_point(color='#2563eb',shape='diamond',filled=True,size=150).encode(y='Projected inventory:Q',tooltip=['Date:T','Confirmed receipts:Q','Projected inventory:Q'])
    zero = alt.Chart(pd.DataFrame({'y': [0]})).mark_rule(color='#c8a27d', strokeDash=[4, 4]).encode(y='y:Q')
    return alt.layer(projected, safety, receipts, confirmed, zero).properties(height=340)


def render_operations(s, ingredients):
    render_page_hero(
        'Operations',
        'Your day-to-day decision center for purchasing, supply risk, and projected inventory.',
        'Action center',
    )
    a,b = st.columns([2,1], vertical_alignment='bottom')
    days = a.selectbox('Planning horizon', [7,14,21,28,60,90], index=[7,14,21,28,60,90].index(st.session_state.get('plan_days',14)), format_func=lambda n:f'{n} days')
    with b.popover('Planning preferences', use_container_width=True):
        buffer = st.slider('Default safety stock (days of average usage)', 0.0, 5.0, st.session_state.get('plan_buffer',1.0), 0.5)
        target = st.slider('Default target coverage (days)',1,7,st.session_state.get('plan_target',4))
        st.caption('Ingredient-specific settings in Inventory take precedence.')
    st.session_state.update(plan_days=days,plan_buffer=buffer,plan_target=target)
    try:
        result = plan(s, date.today(), days, buffer, target)
    except ValueError as e:
        st.error(str(e))
        return

    orders = result['orders']
    summary = result['summary']
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('Forecast units', f"{result['forecast_units']:,.0f}")
    c2.metric('Purchase recommendations', len(result['groups']))
    c3.metric('Suggested spend', f"${sum(o['Cost ($)'] for o in orders):,.2f}")
    c4.metric('Remaining shortage risks', sum(x['First stockout with purchases'] is not None for x in summary))

    top_tabs = st.tabs(['Purchase orders', 'Inventory outlook', 'Ingredient overview'])

    with top_tabs[0]:
        _order_workspace(s, result)

    with top_tabs[1]:
        if not ingredients:
            st.info('Add ingredients first.')
            return
        selected = st.selectbox('Select ingredient', [i.id for i in ingredients], format_func=lambda k: next(i.name for i in ingredients if i.id == k))
        df = pd.DataFrame([r for r in result['daily'] if r['Ingredient ID'] == selected])
        df['Date'] = pd.to_datetime(df['Date'])
        unit = str(df['Unit'].iloc[0])
        chart_df = df.rename(columns={'With purchases': 'Projected inventory', 'Safety stock': 'Safety stock', 'Suggested receipts': 'Suggested receipts', 'Demand': 'Demand'})
        st.altair_chart(_inventory_chart(chart_df[['Date', 'Projected inventory', 'Safety stock', 'Suggested receipts', 'Confirmed receipts', 'Demand']].copy(), unit), use_container_width=True)
        st.caption('Red line: projected stock · Yellow dashed line: safety stock. Projected inventory includes recommended replenishment receipts. Green circles indicate suggested receipts; blue diamonds indicate dated existing orders.')
        display = df[['Date', 'Opening stock', 'Demand', 'Suggested receipts', 'Confirmed receipts', 'With purchases', 'Safety stock']].rename(columns={'With purchases': 'Projected inventory'}).copy()
        display[['Demand', 'Suggested receipts', 'Confirmed receipts', 'Projected inventory', 'Safety stock']] = display[['Demand', 'Suggested receipts', 'Confirmed receipts', 'Projected inventory', 'Safety stock']].round(2)
        st.dataframe(display, use_container_width=True, hide_index=True)

    with top_tabs[2]:
        if summary:
            overview = pd.DataFrame(summary).drop(columns=['Ingredient ID']).rename(columns={
                'On hand': 'On hand',
                'Forecast usage': 'Forecast usage',
                'Safety stock': 'Safety stock',
                
                'First stockout with purchases': 'Remaining shortage date',
                'Ending stock with purchases': 'Projected ending stock',
                'Above horizon demand + buffer': 'Potential excess vs horizon'
            })
            numeric_cols = [c for c in overview.columns if c not in ['Ingredient', 'First stockout risk (no action)', 'Remaining shortage date', 'Unit']]
            overview[numeric_cols] = overview[numeric_cols].round(2)
            st.dataframe(overview, use_container_width=True, hide_index=True)
        else:
            st.info('No ingredient forecast data available.')

    st.caption('Current limits: no lot-level expiry tracking, no modifier-specific demand mix forecast, and no automatic order submission. Existing submitted purchase orders without delivery dates are flagged rather than assumed into receipts.')


def _order_workspace(s, result):
    today=date.today(); groups=result['groups']; on_time,overdue=placed_orders(s,today); unknown=[p for p in overdue if not s.get(ReceiptDate,p.id)]; overdue=[p for p in overdue if s.get(ReceiptDate,p.id)]
    due=[g for g in groups if g['Order date']<=today]
    incoming=[p for p in on_time if s.get(ReceiptDate,p.id).arrival==today]
    st.subheader('Order management')
    st.caption('Record orders you place with suppliers outside PizzaOS. Nothing is transmitted automatically.')
    if st.session_state.get('order_notice'):
        st.success(st.session_state.pop('order_notice'))
    a,b,c=st.columns(3)
    a.metric('Order now',len(due)); b.metric('Deliveries today',len(incoming)); c.metric('Delayed deliveries',len(overdue))
    choices=['Not Yet Placed','Placed']
    # Separate primary navigation from delivery status.
    if st.session_state.get('order_status_view') not in choices:
        st.session_state['order_status_view']=choices[0]
    if st.session_state.pop('show_recorded_order',False):
        st.session_state['order_status_view']='Placed'
        st.session_state['placed_delivery_view']='On Time'
        st.session_state['order_supplier_filter']='All suppliers'
    view=st.radio('Order status',choices,horizontal=True,key='order_status_view')
    names=sorted({g['Supplier'] for g in groups}|{s.get(Supplier,p.supplier_id).name for p in on_time+overdue+unknown if s.get(Supplier,p.supplier_id)})
    supplier=st.selectbox('Filter supplier',['All suppliers']+names,key='order_supplier_filter')
    def notice(message):
        st.session_state['order_notice']=message; st.rerun()
    if view==choices[0]:
        filtered=sorted((g for g in groups if supplier=='All suppliers' or g['Supplier']==supplier), key=lambda g: (g['Order date'],g['Receive date'],g['Supplier']))
        st.caption(f'{len(filtered)} recommendations · ${sum(g["Cost ($)"] for g in filtered):,.2f} estimated spend')
        for g in filtered:
            key=f"review_{g['Lines'][0]['Supplier ID']}_{g['Receive date']}"
            lines=consolidated_lines(g)
            with st.container(border=True):
                x,y=st.columns([3,1]); x.markdown(f"**{g['Supplier']}**"); y.markdown(f"**${g['Cost ($)']:,.2f}**")
                x.caption(f"Order by {g['Order date']:%a, %b %d} · Delivery {g['Receive date']:%a, %b %d}")
                if g['Order date']<=today: st.markdown('**Order now**')
                else: st.caption('Upcoming order')
                if g['Status']!='Ready for review': st.warning(g['Status'])
                st.dataframe(pd.DataFrame(lines)[['Ingredient','Packs','Order quantity','Pack unit','Quantity (base)','Base unit','Cost ($)','Status','Risk date']],hide_index=True,use_container_width=True)
                with st.expander('Why these quantities?'):
                    st.caption('All quantities below use the same units as Inventory. Net requirement = forecast usage + safety stock − opening stock − dated inbound − earlier recommendations. The supplier pack size rounds the requirement up.')
                    fields=['Ingredient','Base unit','Opening on hand','Dated inbound through need','Earlier suggested receipts through need','Forecast usage through need','Safety stock target','Net requirement','Requirement date','Quantity (base)']
                    st.dataframe(pd.DataFrame(g['Lines'])[fields].round(2),hide_index=True,use_container_width=True)
                with st.expander('Review and record order'):
                    with st.form(key):
                        arrival=st.date_input('Expected delivery',value=g['Receive date'],min_value=today)
                        ref=st.text_input('Supplier confirmation / reference (optional)',max_chars=200)
                        quantities={r['Ingredient ID']:st.number_input(f"{r['Ingredient']} · packs ({r['Order quantity']/r['Packs']:g} {r['Pack unit']} each)",min_value=0,value=int(r['Packs']),step=1,key=f"{key}_{r['Ingredient ID']}") for r in lines}
                        acknowledge=st.checkbox('Supplier accepted any below-minimum quantities or order value')
                        confirmed=st.checkbox('I have placed this order outside PizzaOS')
                        if st.form_submit_button('Record as placed',type='primary'):
                            if not confirmed: st.error('Confirm that the order has actually been placed.')
                            else:
                                try:
                                    pid=mark_placed(s,g,quantities,arrival,ref,acknowledge)
                                    st.session_state['show_recorded_order']=True
                                    notice(f'Order #{pid} recorded. Incoming supply and recommendations recalculated.')
                                except Exception as e: s.rollback(); st.error(str(e))
        if filtered:
            df=pd.DataFrame([o for g in filtered for o in g['Lines']]).drop(columns=['Ingredient ID','Supplier ID']); st.download_button('Export recommendations',df.to_csv(index=False),'purchase_recommendations.csv','text/csv')
        else: st.info('No recommendations match this view.')
        if result['actions']:
            with st.expander('Purchasing issues to resolve',expanded=True):
                for action in result['actions']: st.warning(f"{action['Ingredient']}: {action['Recommended action']}")
    else:
        def matches(p):
            return supplier=='All suppliers' or (s.get(Supplier,p.supplier_id) and s.get(Supplier,p.supplier_id).name==supplier)
        on_time_filtered=[p for p in on_time if matches(p)]
        delayed_filtered=[p for p in overdue if matches(p)]
        a,b=st.columns(2)
        a.metric('On Time',len(on_time_filtered))
        b.metric('Delayed',len(delayed_filtered))
        delivery_view=st.radio('Delivery status',['On Time','Delayed'],horizontal=True,key='placed_delivery_view')
        items=on_time_filtered if delivery_view=='On Time' else delayed_filtered
        st.caption('Due today is on time. Delayed means the expected date has passed.')
        undated=[p for p in unknown if matches(p)]
        if delivery_view=='On Time' and undated:
            st.info('Orders with an unknown delivery date are shown below for date confirmation; they are not counted as on time or delayed.')
            items=items+undated
        if not items: st.info('No open orders in this category.')
        for po in items:
            rd=s.get(ReceiptDate,po.id); sup=s.get(Supplier,po.supplier_id); ref=s.get(ExternalOrderReference,po.id)
            outstanding={l.id:l.packs-received(s,l) for l in po.lines}; value=sum(outstanding[l.id]*l.unit_cost for l in po.lines)
            with st.container(border=True):
                x,y=st.columns([3,1]); x.markdown(f"**{sup.name if sup else 'Unknown supplier'} · Order #{po.id}**"); y.markdown(f'**${value:,.2f}**'); y.caption('Outstanding value')
                x.caption(f"Expected {rd.arrival:%a, %b %d}" if rd else 'Expected date unknown')
                if ref and ref.reference: st.caption('Supplier reference: '+ref.reference)
                if rd and rd.arrival<today: st.error(f'{(today-rd.arrival).days} days overdue · verify delivery before ordering replacements')
                elif not rd: st.warning('Confirm expected delivery date')
                elif rd.arrival==today: st.markdown('**Due today**')
                st.dataframe([{'Ingredient':l.ingredient.name,'Ordered packs':l.packs,'Received packs':received(s,l),'Outstanding packs':outstanding[l.id],'Pack size':l.pack_size,'Unit':l.pack_unit} for l in po.lines],hide_index=True,use_container_width=True)
                with st.expander('Record delivery / update order'):
                    with st.form(f'receipt_{po.id}'):
                        qty={l.id:st.number_input(f'{l.ingredient.name}: packs received',min_value=0,max_value=outstanding[l.id],value=outstanding[l.id],key=f'recv_{l.id}') for l in po.lines if outstanding[l.id]>0}
                        st.caption('Defaults to all outstanding packs. Reduce quantities for partial deliveries.')
                        if st.form_submit_button('Record receipt',type='primary'):
                            try: receive_po(s,po,qty); notice(f'Order #{po.id}: receipt recorded and inventory updated.')
                            except Exception as e: s.rollback(); st.error(str(e))
                    with st.form(f'reschedule_{po.id}'):
                        new_date=st.date_input('Revised expected delivery',value=max(today,rd.arrival) if rd else today,min_value=today)
                        if st.form_submit_button('Update delivery date'):
                            s.merge(ReceiptDate(purchase_order_id=po.id,arrival=new_date)); audit(s,po,f'Delivery rescheduled to {new_date}'); s.commit(); notice(f'Order #{po.id} rescheduled.')
                    if st.checkbox('Confirm cancellation of outstanding packs',key=f'cancel_confirm_{po.id}'):
                        if st.button('Cancel remaining quantity',key=f'cancel_{po.id}'):
                            try: cancel_remaining(s,po); notice(f'Order #{po.id}: outstanding balance cancelled. Previous receipts retained.')
                            except Exception as e: s.rollback(); st.error(str(e))
    with st.expander('Completed and cancelled order history'):
        closed=s.query(PurchaseOrder).filter(PurchaseOrder.status.in_(['received','cancelled'])).order_by(PurchaseOrder.id.desc()).limit(100).all()
        st.dataframe([{'Order':p.id,'Supplier':s.get(Supplier,p.supplier_id).name if s.get(Supplier,p.supplier_id) else 'Unknown','Status':p.status.title(),'Ordered value':round(sum(l.packs*l.unit_cost for l in p.lines),2),'Received value':round(sum(received(s,l)*l.unit_cost for l in p.lines),2)} for p in closed],hide_index=True,use_container_width=True)
