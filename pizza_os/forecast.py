"""Daily demand forecasting, chronological validation and persistent overrides."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from math import sqrt, isfinite
from statistics import mean
from sqlalchemy import func, Date, Integer, Float, String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base, SalesLine, SalesOrder, MenuConfiguration, MenuItem

class ForecastOverride(Base):
    __tablename__ = 'forecast_overrides'
    configuration_id: Mapped[int] = mapped_column(ForeignKey('menu_configurations.id'), primary_key=True)
    target_date: Mapped[date] = mapped_column(Date, primary_key=True)
    mode: Mapped[str] = mapped_column(String(20))
    value: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(300))

class ForecastSettings(Base):
    __tablename__ = 'forecast_settings'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lookback: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(30))

METHODS = ['Auto', 'Weekday average', 'Recent weighted weekday', 'Seasonal trend']

def settings(session):
    obj = session.get(ForecastSettings, 1)
    return (obj.lookback, obj.method) if obj else (56, 'Auto')

def history(session, cutoff, lookback):
    start = cutoff - timedelta(days=lookback)
    rows = session.query(func.date(SalesOrder.sold_at), SalesLine.configuration_id, func.sum(SalesLine.quantity)).join(SalesLine, SalesLine.sales_order_id == SalesOrder.id).filter(SalesOrder.sold_at >= datetime.combine(start,time.min), SalesOrder.sold_at < datetime.combine(cutoff,time.min)).group_by(func.date(SalesOrder.sold_at),SalesLine.configuration_id).all()
    if not rows: return {}
    first = min(date.fromisoformat(str(r[0])) for r in rows)
    data = defaultdict(dict)
    for day, cid, qty in rows: data[cid][date.fromisoformat(str(day))] = float(qty)
    return {cid:[(first+timedelta(days=i), values.get(first+timedelta(days=i),0.0)) for i in range((cutoff-first).days)] for cid,values in data.items()}

def predict(hist, target, method):
    if not hist: return 0.0
    same = [(d,y) for d,y in hist if d.weekday()==target.weekday()]
    if not same: return max(0.,mean(y for _,y in hist))
    base = mean(y for _,y in same)
    if method == 'Recent weighted weekday':
        weights = [0.8**((hist[-1][0]-d).days/7) for d,_ in same]
        return max(0.,sum(w*y for w,(_,y) in zip(weights,same))/sum(weights))
    if method == 'Seasonal trend' and len(hist)>=21:
        weekday = {w:mean([y for d,y in hist if d.weekday()==w] or [base]) for w in range(7)}
        xs = list(range(len(hist))); center=mean(xs)
        residuals=[y-weekday[d.weekday()] for d,y in hist]
        slope=sum((x-center)*r for x,r in zip(xs,residuals))/sum((x-center)**2 for x in xs)
        x=(target-hist[0][0]).days
        # Limit trend extrapolation to avoid runaway forecasts on short histories.
        change=max(-base*.5,min(base*.5,slope*(x-center)))
        return max(0.,base+change)
    return max(0.,base)

def validate(hist):
    if len(hist)<21: return {}, []
    n=min(14,len(hist)-14)
    train,test=hist[:-n],hist[-n:]
    scores={}
    for method in METHODS[1:]:
        errors=[y-predict(train,d,method) for d,y in test]
        scores[method]={'mae':mean(abs(e) for e in errors),'rmse':sqrt(mean(e*e for e in errors)), 'wape':sum(abs(e) for e in errors)/sum(y for _,y in test) if sum(y for _,y in test)>0 else None}
    return scores,test

def apply_override(base, override):
    if not override: return base
    if override.mode=='Set units': return max(0.,override.value)
    if override.mode=='Percent change': return max(0.,base*(1+override.value/100))
    return max(0.,base+override.value)

def build_forecast(session, start, days, lookback=None, method=None, cutoff=None):
    cutoff=cutoff or min(date.today(),start)
    saved_lookback,saved_method=settings(session)
    lookback=lookback or saved_lookback; method=method or saved_method
    histories=history(session,cutoff,lookback)
    configs=session.query(MenuConfiguration).join(MenuItem).filter(MenuConfiguration.active==True,MenuItem.active==True).all()
    overrides={(o.configuration_id,o.target_date):o for o in session.query(ForecastOverride).filter(ForecastOverride.target_date>=start,ForecastOverride.target_date<start+timedelta(days=days)).all()}
    result=[]; diagnostics={}
    for cfg in configs:
        hist=histories.get(cfg.id,[]); scores,_=validate(hist)
        chosen=min(scores,key=lambda m:scores[m]['mae']) if method=='Auto' and scores else ('Weekday average' if method=='Auto' else method)
        diagnostics[cfg.id]=(chosen,scores)
        for i in range(days):
            day=start+timedelta(days=i); base=predict(hist,day,chosen); o=overrides.get((cfg.id,day))
            result.append({'date':day,'configuration_id':cfg.id,'item':cfg.menu_item.name+' / '+cfg.name,'baseline':base,'forecast':apply_override(base,o),'reason':o.reason if o else '', 'method':chosen})
    return result,histories,diagnostics

def forecast_configurations(session,target_date,lookback_days=None):
    rows,_,_=build_forecast(session,target_date,1,lookback=lookback_days)
    return {r['configuration_id']:r['forecast'] for r in rows}

def save_override(session,cid,start,end,mode,value,reason):
    if mode not in ('Set units','Percent change','Add units') or not isfinite(value) or not reason.strip() or end<start or (end-start).days>365 or (mode=='Set units' and value<0) or (mode=='Percent change' and value< -100): raise ValueError('Invalid adjustment, date range or reason.')
    if session.get(MenuConfiguration,cid) is None: raise ValueError('Unknown configuration.')
    for i in range((end-start).days+1):
        d=start+timedelta(days=i)
        session.merge(ForecastOverride(configuration_id=cid,target_date=d,mode=mode,value=value,reason=reason.strip()))
    session.commit()
