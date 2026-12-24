import threading
from datetime import timedelta
from types import SimpleNamespace
import pytest
from app.market_data.collector import Collector,collector_lock
from app.market_data.provider import DataError,TransientDataError
from app.storage.db import initialize,connect
from test_market_data import T,bar


class FakeStream:
    def __init__(self): self.stopped=threading.Event()
    def subscribe_bars(self,handler,*symbols): self.handler=handler
    def subscribe_updated_bars(self,*args): pass
    def run(self): self.stopped.wait(5)
    def stop(self): self.stopped.set()


def test_lock_prevents_duplicate_worker(tmp_path):
    p=tmp_path/'db'
    with collector_lock(p):
        with pytest.raises(DataError):
            with collector_lock(p): pass
    with collector_lock(p): pass


def test_restart_repair_cursor_and_watchlist(tmp_path):
    p=tmp_path/'db';initialize(p)
    with connect(p) as c: c.execute("UPDATE watchlist SET enabled=0 WHERE symbol<>'SPY'")
    calls=[]
    def fetch(symbol,start,end,*args): calls.append((start,end)); return []
    provider=SimpleNamespace(bars=fetch,calendar=lambda *args:[],assets=lambda:[SimpleNamespace(symbol='SPY',asset_class='us_equity',status='active',tradable=True,exchange='ARCA',name='SPDR S&P 500 ETF')])
    worker=Collector(p,provider,stream_factory=FakeStream,now=lambda:T+timedelta(days=3))
    worker.cycle(); worker.stop_stream()
    worker2=Collector(p,provider,stream_factory=FakeStream,now=lambda:T+timedelta(days=3,minutes=5))
    worker2.cycle();worker2.stop_stream()
    assert calls[-1][0] == calls[-2][1]-timedelta(minutes=5)
    with connect(p) as c: assert c.execute('SELECT count(*) FROM collector_cursors').fetchone()[0]==1


def test_repair_failure_does_not_advance(tmp_path):
    p=tmp_path/'db';initialize(p)
    def fail(*args): raise TransientDataError('offline')
    worker=Collector(p,SimpleNamespace(bars=fail),now=lambda:T+timedelta(days=3))
    with pytest.raises(TransientDataError): worker.repair(['SPY'])
    with connect(p) as c: assert c.execute('SELECT count(*) FROM collector_cursors').fetchone()[0]==0


def test_callback_invalid_bar_stops_and_corrections_upsert(tmp_path):
    import asyncio
    p=tmp_path/'db';initialize(p)
    worker=Collector(p,None,stream_factory=FakeStream,now=lambda:T+timedelta(days=3))
    worker.start_stream(['SPY'])
    asyncio.run(worker.stream.handler(bar()))
    asyncio.run(worker.stream.handler(bar(price=102)))
    with connect(p) as c:
        assert c.execute('SELECT count(*) FROM bars').fetchone()[0]==1
        assert c.execute('SELECT close FROM bars').fetchone()[0]==102
    asyncio.run(worker.stream.handler(SimpleNamespace()))
    assert worker.failed.is_set()
    worker.stop_stream()
    with pytest.raises(DataError):worker.cycle()


def test_reconnect_backoff_and_graceful_stop(tmp_path):
    p=tmp_path/'db';initialize(p)
    worker=Collector(p,None)
    class Stop:
        def __init__(self):self.waits=[]
        def is_set(self):return len(self.waits)==3
        def wait(self,delay):self.waits.append(delay)
    stop=Stop()
    def fail():raise TransientDataError('offline')
    worker.cycle=fail
    worker.run(stop)
    assert stop.waits==[5,10,20]
    with connect(p) as c:assert c.execute('SELECT status FROM worker').fetchone()[0]=='stopped'
