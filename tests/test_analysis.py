from datetime import date,datetime,UTC,timedelta
from types import SimpleNamespace
import pytest
from alpaca.trading.models import Calendar
from app.storage.db import initialize,connect
from app.storage.market import save_bars,read_bars
from app.market_data.sessions import sync_calendar
from app.market_data.analysis import aggregate,quality
from test_market_data import bar


def test_aggregation_gaps_early_close_and_isolation(tmp_path):
    p=tmp_path/'db';initialize(p)
    sync_calendar(p,SimpleNamespace(calendar=lambda *a:[Calendar(date='2026-11-27',open='09:30',close='13:00')]),date(2026,11,27),date(2026,11,27))
    start=datetime(2026,11,27,14,30,tzinfo=UTC);end=start+timedelta(minutes=210)
    bars=[bar(start+timedelta(minutes=i),100+i) for i in range(210) if i!=2]
    with connect(p) as c:
        save_bars(c,bars)
        rows=read_bars(c,'SPY',start,end)
        result=aggregate(c,rows,'1Hour')
        assert [r['expected_minutes'] for r in result]==[60,60,60,30]
        assert result[0]['complete'] is False and result[-1]['complete'] is True
        assert result[0]['volume']==590 and result[0]['open']==100 and result[0]['close']==159
        daily=aggregate(c,rows,'1Day')[0]
        assert daily['observed_minutes']==209 and daily['expected_minutes']==210
        report=quality(c,rows,start,end,now=end+timedelta(hours=1))
        assert report['missing_regular_minutes']==1 and not report['stale']
        assert report['unknown_calendar_days']==[]
        with pytest.raises(ValueError): aggregate(c,rows+[dict(rows[0],feed='sip')])


def test_quality_unknown_calendar_and_no_fill(tmp_path):
    p=tmp_path/'db';initialize(p)
    start=datetime(2026,11,27,14,30,tzinfo=UTC)
    with connect(p) as c:
        report=quality(c,[],start,start+timedelta(hours=1))
        assert report['unknown_calendar_days']==['2026-11-27']
        assert report['expected_regular_minutes']==0
        assert aggregate(c,[])==[]
