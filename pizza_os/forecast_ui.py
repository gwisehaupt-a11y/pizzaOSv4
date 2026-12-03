"""Streamlit forecasting workspace."""
from datetime import date
import altair as alt
import pandas as pd
import streamlit as st
from .forecast import METHODS, ForecastSettings, ForecastOverride, settings, build_forecast, save_override
from .ui import render_page_hero


def _forecast_chart(combined: pd.DataFrame):
    data = combined.reset_index().rename(columns={'index': 'Date'})
    actual = alt.Chart(data).mark_line(color='#7b5b46', strokeWidth=2.5).encode(
        x=alt.X('Date:T', title='Date'),
        y=alt.Y('Actual sales:Q', title='Menu units')
    )
    baseline = alt.Chart(data).mark_line(color='#f4a261', strokeWidth=2, strokeDash=[6, 5]).encode(
        x='Date:T', y='Baseline forecast:Q'
    )
    adjusted = alt.Chart(data).mark_line(color='#d62828', strokeWidth=4).encode(
        x='Date:T', y='Adjusted forecast:Q'
    )
    return alt.layer(actual, baseline, adjusted).properties(height=360)


def render_forecasting(s, configs):
    render_page_hero(
        'Forecasting',
        'Project future sales, compare them with history, and apply business judgment through saved manual interventions.',
        'Demand planning',
    )
    active = [c for c in configs if c.active and c.menu_item.active]
    if not active:
        st.info('Add an active menu configuration first.')
        return

    today = date.today()
    saved_days, saved_method = settings(s)
    with st.expander('Forecast model settings', expanded=False):
        with st.form('forecast_settings'):
            lookback = st.slider('History window (days)', 28, 365, saved_days)
            method = st.selectbox('Forecast method', METHODS, index=METHODS.index(saved_method))
            st.caption('Auto selection chooses the lowest validation MAE separately for each menu configuration.')
            if st.form_submit_button('Save forecast settings'):
                s.merge(ForecastSettings(id=1, lookback=lookback, method=method))
                s.commit()
                st.rerun()

    a, b = st.columns(2)
    start = a.date_input('Forecast starts', today, min_value=today, key='forecast_start')
    horizon = b.selectbox('Forecast horizon', [7,14,28,60,90], index=2, format_func=lambda n:f'{n} days')
    selection = st.selectbox(
        'View sales for',
        [None] + [c.id for c in active],
        format_func=lambda k: 'All menu items' if k is None else next(c.menu_item.name + ' / ' + c.name for c in active if c.id == k)
    )

    rows, histories, diagnostics = build_forecast(s, start, horizon)
    visible = [r for r in rows if selection is None or r['configuration_id'] == selection]
    df = pd.DataFrame(visible)
    daily = df.groupby('date')[['baseline', 'forecast']].sum().rename(columns={'baseline': 'Baseline forecast', 'forecast': 'Adjusted forecast'})
    history_rows = [(d, y) for cid, h in histories.items() if selection is None or cid == selection for d, y in h]
    historical = pd.DataFrame(history_rows, columns=['date', 'Actual sales']).groupby('date').sum() if history_rows else pd.DataFrame(columns=['Actual sales'])
    combined = pd.concat([historical, daily], axis=1).sort_index()
    combined.index = pd.to_datetime(combined.index)
    combined.index.name = 'Date'

    x, y, z = st.columns(3)
    x.metric('Baseline units', f'{df.baseline.sum():,.0f}')
    y.metric('Adjusted units', f'{df.forecast.sum():,.0f}', delta=f'{df.forecast.sum() - df.baseline.sum():+,.0f} units')
    z.metric('Days with interventions', int(df.loc[df.reason != '', 'date'].nunique()))

    if historical.empty:
        st.warning('No historical sales are available for this selection. The forecast will rely heavily on model defaults and any saved adjustments.')
    st.altair_chart(_forecast_chart(combined), use_container_width=True)
    st.caption('Actual sales appear in brown, the baseline model forecast in orange, and the final adjusted forecast in red.')

    t1, t2, t3 = st.tabs(['Manual interventions', 'Daily forecast detail', 'Model performance'])

    with t1:
        st.markdown('### Adjust expected sales')
        st.caption('Use interventions for promotions, local events, store closures, or large catering orders. Interventions are saved and automatically flow into Operations.')
        with st.form('manual_override'):
            cid = st.selectbox('Menu configuration', [c.id for c in active], format_func=lambda k: next(c.menu_item.name + ' / ' + c.name for c in active if c.id == k))
            a, b = st.columns(2)
            first = a.date_input('From', start, min_value=today)
            last = b.date_input('Through', start, min_value=today)
            mode = st.selectbox('Adjustment type', ['Percent change', 'Set units', 'Add units'])
            value = st.number_input('Adjustment value (% or units per day)', value=20.0, step=1.0)
            reason = st.text_input('Reason')
            if st.form_submit_button('Save intervention'):
                try:
                    save_override(s, cid, first, last, mode, value, reason)
                    st.rerun()
                except Exception as e:
                    s.rollback()
                    st.error(str(e))

        overrides = s.query(ForecastOverride).filter(ForecastOverride.target_date >= today).order_by(ForecastOverride.target_date, ForecastOverride.configuration_id).all()
        names = {c.id: c.menu_item.name + ' / ' + c.name for c in configs}
        if overrides:
            st.dataframe([
                {'Date': o.target_date, 'Menu configuration': names.get(o.configuration_id, str(o.configuration_id)), 'Type': o.mode, 'Value': o.value, 'Reason': o.reason}
                for o in overrides
            ], use_container_width=True, hide_index=True)
            with st.form('remove_override'):
                ids = st.multiselect('Select saved interventions to remove', list(range(len(overrides))), format_func=lambda i: f'{overrides[i].target_date} · {names.get(overrides[i].configuration_id)} · {overrides[i].reason}')
                if st.form_submit_button('Remove selected interventions'):
                    for i in ids:
                        s.delete(overrides[i])
                    s.commit()
                    st.rerun()
        else:
            st.info('No future interventions are saved.')

    with t2:
        detail = df[['date', 'item', 'baseline', 'forecast', 'reason', 'method']].copy()
        detail[['baseline', 'forecast']] = detail[['baseline', 'forecast']].round(2)
        detail = detail.rename(columns={'date': 'Date', 'item': 'Menu item', 'baseline': 'Baseline units', 'forecast': 'Adjusted units', 'reason': 'Intervention reason', 'method': 'Method'})
        st.dataframe(detail, use_container_width=True, hide_index=True)
        st.download_button('Download forecast CSV', detail.to_csv(index=False), 'sales_forecast.csv', 'text/csv')

    with t3:
        scores = [
            {
                'Menu configuration': names[cid],
                'Model': m,
                'Selected': m == chosen,
                'MAE (units)': round(v['mae'], 2),
                'RMSE': round(v['rmse'], 2),
                'WAPE (%)': round(v['wape'] * 100, 1) if v['wape'] is not None else None,
            }
            for cid, (chosen, metrics) in diagnostics.items() if selection is None or cid == selection
            for m, v in metrics.items()
        ]
        if scores:
            st.dataframe(scores, use_container_width=True, hide_index=True)
        else:
            st.info('At least 21 days of history are needed for model validation.')
        st.caption('Scores are based on a chronological holdout of up to 14 days. Lower errors are better. Auto-selection uses this same holdout, so treat it as directional rather than a final production benchmark.')
