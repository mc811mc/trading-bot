from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import pytest
from requests import Request, Response
from requests.adapters import HTTPAdapter

from app.market_data.models import Bar
from app.market_data.download import download
from app.market_data.provider import DataError, ReadAdapter
from app.storage.db import initialize, connect
from app.storage.market import save_bars, coverage

T = datetime(2026, 11, 25, 15, tzinfo=UTC)


def bar(t=T, price=100):
    return Bar("SPY", t, price, price+1, price-1, price, 10, 2, price)


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "market.sqlite3"
    initialize(path)
    return path


def test_resume_and_atomic_chunks(database):
    calls = []
    def fetch(symbol, start, end, *args):
        calls.append(start)
        if len(calls) == 2:
            raise DataError("Disconnected")
        return [bar(start)]
    provider = SimpleNamespace(bars=fetch)
    with pytest.raises(DataError):
        download(database, provider, "SPY", T, T+timedelta(days=2))
    with connect(database) as c:
        assert coverage(c)[0]["bars"] == 1
    download(database, provider, "SPY", T, T+timedelta(days=2))
    assert calls == [T, T+timedelta(days=1), T+timedelta(days=1)]
    with connect(database) as c:
        assert coverage(c)[0]["bars"] == 2
        assert c.execute("SELECT status FROM downloads").fetchone()[0] == "complete"


def test_dedup_feed_adjustment_and_authoritative_repair(database):
    with connect(database) as c:
        save_bars(c, [bar()], source="stream")
        save_bars(c, [bar(price=101)])
        save_bars(c, [bar(price=99)], source="stream")
        save_bars(c, [bar()], "sip")
        save_bars(c, [bar()], "iex", "all")
        assert len(coverage(c)) == 3
        assert c.execute("SELECT close FROM bars WHERE feed='iex' AND adjustment='raw'").fetchone()[0] == 101


@pytest.mark.parametrize("change", [{"open":float('nan')}, {"low":102}, {"volume":-1},
                                  {"timestamp":T.replace(tzinfo=None)}, {"timestamp":T.replace(second=1)}])
def test_invalid_bar(change):
    values = dict(vars(bar()))
    values.update(change)
    with pytest.raises(ValueError):
        Bar(**values)


@pytest.mark.parametrize("method,url", [("POST","https://data.alpaca.markets/v2/stocks/bars"),
    ("GET","https://api.alpaca.markets/v2/account"), ("GET","http://data.alpaca.markets/v2/stocks/bars")])
def test_market_transport_blocks(method,url):
    with pytest.raises(DataError):
        ReadAdapter({"https://data.alpaca.markets/v2/stocks/bars"}).send(Request(method,url).prepare())


def test_retries_and_redirect_block(monkeypatch):
    replies = iter([429,503,200,302])
    def send(*args,**kwargs):
        assert kwargs['timeout'] == (3.05,15)
        r=Response(); r.status_code=next(replies); r._content=b'{}'; r._content_consumed=True; return r
    monkeypatch.setattr(HTTPAdapter,"send",send)
    adapter=ReadAdapter({"https://data.alpaca.markets/v2/stocks/bars"},wait=lambda _:None)
    request=Request("GET","https://data.alpaca.markets/v2/stocks/bars").prepare()
    assert adapter.send(request).status_code == 200
    with pytest.raises(DataError): adapter.send(request)


def test_recent_history_rejected(database):
    with pytest.raises(ValueError):
        download(database,None,"SPY",T,T+timedelta(minutes=1),now=T)


def test_download_cancellation_retains_committed_cursor(database):
    import threading
    stopped=threading.Event()
    def fetch(symbol,start,end,*args):
        stopped.set()
        return [bar(start)]
    download(database,SimpleNamespace(bars=fetch),'SPY',T,T+timedelta(days=3),stop=stopped)
    with connect(database) as c:
        assert coverage(c)[0]['bars']==1
        row=c.execute('SELECT cursor,status FROM downloads').fetchone()
        assert datetime.fromisoformat(row['cursor'])==T+timedelta(days=1)
        assert row['status']=='running'


def test_transaction_rollback_preserves_bars(database):
    with pytest.raises(RuntimeError):
        with connect(database) as c:
            save_bars(c,[bar()]);raise RuntimeError('disk failure')
    with connect(database) as c:assert coverage(c)==[]
