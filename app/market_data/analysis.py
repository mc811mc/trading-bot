"""Session-aligned aggregation and descriptive quality checks, never signals."""
from datetime import UTC, datetime, timedelta
import numpy as np
import pandas as pd
from app.market_data.models import stamp, utc
from app.market_data.sessions import NEW_YORK, session_at

TIMEFRAMES={'1Min':1,'5Min':5,'15Min':15,'30Min':30,'1Hour':60,'1Day':1440}


def aggregate(connection, rows, timeframe='5Min', session='regular'):
    if timeframe not in TIMEFRAMES or session not in {'regular','pre_market','after_hours'}:
        raise ValueError('Unsupported timeframe or session.')
    if not rows:
        return []
    identities={(r['symbol'],r['feed'],r['adjustment']) for r in rows}
    if len(identities)!=1:
        raise ValueError('Aggregate one symbol/feed/adjustment at a time.')
    frame=pd.DataFrame(rows).drop_duplicates('timestamp',keep='last').sort_values('timestamp')
    frame['instant']=pd.to_datetime(frame['timestamp'],utc=True)
    bins={}
    for row in frame.to_dict('records'):
        instant=row['instant'].to_pydatetime()
        if session_at(connection,instant)!=session:
            continue
        day=instant.astimezone(NEW_YORK).date().isoformat()
        schedule=connection.execute('SELECT * FROM sessions WHERE day=?',(day,)).fetchone()
        fields={'regular':('open','close'),'pre_market':('extended_open','open'),
                'after_hours':('close','extended_close')}[session]
        opened,closed=(datetime.fromisoformat(schedule[f]) for f in fields)
        minutes=TIMEFRAMES[timeframe]
        offset=int((instant-opened).total_seconds()//60)
        anchor=opened+timedelta(minutes=(offset//minutes)*minutes)
        end=min(anchor+timedelta(minutes=minutes),closed)
        bins.setdefault((anchor,end),[]).append(row)
    output=[]
    for (anchor,end),items in sorted(bins.items()):
        group=pd.DataFrame(items)
        volume=float(group.volume.sum())
        vwap=None
        if volume>0 and group.vwap.notna().all():
            vwap=float(np.average(group.vwap,weights=group.volume))
        expected=int((end-anchor).total_seconds()/60)
        output.append(dict(symbol=items[0]['symbol'],feed=items[0]['feed'],adjustment=items[0]['adjustment'],
                           timestamp=stamp(anchor),end=stamp(end),timeframe=timeframe,session=session,
                           open=float(group.open.iloc[0]),high=float(group.high.max()),low=float(group.low.min()),
                           close=float(group.close.iloc[-1]),volume=volume,trade_count=int(group.trade_count.sum()),
                           vwap=vwap,observed_minutes=len(group),expected_minutes=expected,
                           complete=len(group)==expected))
    return output


def quality(connection,rows,start,end,*,now=None):
    start,end=utc(start),utc(end)
    now=utc(now or datetime.now(UTC))
    if start>=end: raise ValueError('Empty quality interval.')
    identities={(r['symbol'],r['feed'],r['adjustment']) for r in rows}
    if len(identities)>1: raise ValueError('Inspect one dataset at a time.')
    times=[datetime.fromisoformat(r['timestamp']) for r in rows]
    actual=set(times)
    expected=set()
    for row in connection.execute('SELECT open,close FROM sessions WHERE open IS NOT NULL'):
        opened,closed=(datetime.fromisoformat(v) for v in row)
        t=max(opened,start.replace(second=0,microsecond=0))
        if t<start: t+=timedelta(minutes=1)
        while t<min(closed,end,now.replace(second=0,microsecond=0)):
            expected.add(t); t+=timedelta(minutes=1)
    latest=max(times) if times else None
    current_session=session_at(connection,now)
    # Staleness only makes sense for current monitoring, not arbitrary old history.
    monitoring=end>=now-timedelta(minutes=20)
    stale=monitoring and current_session=='regular' and (latest is None or now-latest>timedelta(minutes=20))
    day=start.astimezone(NEW_YORK).date()
    last=(end-timedelta(microseconds=1)).astimezone(NEW_YORK).date()
    unknown_days=[]
    while day<=last:
        if connection.execute('SELECT 1 FROM sessions WHERE day=?',(day.isoformat(),)).fetchone() is None:
            unknown_days.append(day.isoformat())
        day+=timedelta(days=1)
    return dict(bars=len(rows),duplicate_timestamps=len(times)-len(actual),
                zero_volume_bars=sum(r['volume']==0 for r in rows),
                expected_regular_minutes=len(expected),observed_regular_minutes=len(expected & actual),
                missing_regular_minutes=len(expected-actual),
                missing_examples=[stamp(t) for t in sorted(expected-actual)[:20]],
                unknown_calendar_days=unknown_days,stale=stale,current_session=current_session,
                last_bar=stamp(latest) if latest else None,
                note='Missing minutes are candidates for review: IEX omits minutes with no qualifying trades. No prices are filled.')
