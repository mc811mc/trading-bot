from datetime import date, datetime, UTC
from types import SimpleNamespace
from alpaca.trading.models import Calendar
from app.market_data.sessions import sync_calendar, session_at, display_times
from app.storage.db import initialize, connect


def test_early_close_holiday_and_unknown(tmp_path):
    path=tmp_path/'db'; initialize(path)
    provider=SimpleNamespace(calendar=lambda *a:[Calendar(date='2026-11-27',open='09:30',close='13:00',session_open='0400',session_close='1700')])
    sync_calendar(path,provider,date(2026,11,26),date(2026,11,29))
    with connect(path) as c:
        def at(s): return session_at(c,datetime.fromisoformat(s))
        assert at('2026-11-27T14:30:00+00:00')=='regular'
        assert at('2026-11-27T18:00:00+00:00')=='after_hours'
        assert at('2026-11-27T10:00:00+00:00')=='pre_market'
        assert at('2026-11-27T23:00:00+00:00')=='unverified_extended'
        assert at('2026-11-26T15:00:00+00:00')=='closed'
        assert at('2026-11-29T15:00:00+00:00')=='closed'
        assert at('2026-11-30T15:00:00+00:00')=='unknown'


def test_dst_calendar_localization(tmp_path):
    path=tmp_path/'db'; initialize(path)
    records=[Calendar(date=d,open='09:30',close='16:00') for d in ['2026-03-06','2026-03-09']]
    sync_calendar(path,SimpleNamespace(calendar=lambda *a:records),date(2026,3,6),date(2026,3,9))
    with connect(path) as c:
        rows=c.execute('SELECT open FROM sessions WHERE open IS NOT NULL ORDER BY day').fetchall()
        assert '14:30' in rows[0][0] and '13:30' in rows[1][0]
    assert display_times(datetime(2026,3,9,13,30,tzinfo=UTC))['Seoul'].endswith('22:30:00+09:00')
