"""Independent IEX collector. Streaming bars plus restart-safe historical repair."""
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import fcntl
import logging
from pathlib import Path
import threading

from alpaca.data.live import StockDataStream
from alpaca.data.enums import DataFeed
from app.config import load_settings
from app.market_data.eligibility import refresh_assets, require_eligible
from app.market_data.download import download, historical_cutoff
from app.market_data.models import Bar, stamp
from app.market_data.provider import DataError, TransientDataError
from app.market_data.sessions import NEW_YORK, sync_calendar, session_at
from app.storage.db import connect, active_symbols
from app.storage.market import save_bars, worker_status

logger=logging.getLogger(__name__)


@contextmanager
def collector_lock(path):
    """OS releases the lock on a crash; no stale PID recovery guesswork."""
    lock=Path(str(path)+'.collector.lock')
    lock.parent.mkdir(parents=True,exist_ok=True)
    with lock.open('a') as handle:
        try:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise DataError("Another collector is already running for this database.") from None
        try:
            yield
        finally:
            fcntl.flock(handle,fcntl.LOCK_UN)


def make_stream():
    settings=load_settings()
    # SDK error logs may contain raw provider exceptions. Emit our own fixed events.
    for name in ('alpaca.data.live.websocket','websockets.client'):
        sdk_logger=logging.getLogger(name)
        sdk_logger.handlers=[logging.NullHandler()]
        sdk_logger.propagate=False
    return StockDataStream(settings.api_key,settings.secret_key,feed=DataFeed.IEX,
                           data_timeout=90,websocket_params={'ping_interval':20,'ping_timeout':20})


class Collector:
    def __init__(self,path,provider,*,stream_factory=make_stream,now=lambda:datetime.now(UTC)):
        self.path,self.provider,self.stream_factory,self.now=path,provider,stream_factory,now
        self.stream=None
        self.thread=None
        self.symbols=()
        self.failed=threading.Event()
        self.last_bar=None
        self.calendar_day=None
        self.stop_event=threading.Event()

    def stop_stream(self):
        if self.stream is not None:
            self.stream.stop()
            self.thread.join(timeout=15)
            if self.thread.is_alive():
                raise DataError("Stream did not stop; refusing to open another connection.")
            self.stream=None
            self.thread=None

    def start_stream(self,symbols):
        self.stop_stream()
        self.symbols=tuple(symbols)
        if not symbols:
            return
        self.stream=self.stream_factory()
        async def receive(raw):
            try:
                b=Bar.from_sdk(raw)
                if b.symbol not in self.symbols or b.timestamp > self.now():
                    raise ValueError("Unexpected stream bar.")
                with connect(self.path) as c:
                    save_bars(c,[b],source='stream')
                self.last_bar=self.now()
            except Exception:
                logger.error('collector_bar_rejected')
                self.failed.set()
                self.stream.stop()
        self.stream.subscribe_bars(receive,*symbols)
        self.stream.subscribe_updated_bars(receive,*symbols)
        def run():
            try:
                self.stream.run()
            except Exception:
                logger.warning('collector_stream_disconnected')
        self.thread=threading.Thread(target=run,name='iex-stream',daemon=True)
        self.thread.start()

    def repair(self,symbols):
        end=historical_cutoff(self.now())
        for symbol in symbols:
            if self.stop_event.is_set():
                return
            with connect(self.path,readonly=True) as c:
                row=c.execute('SELECT cursor FROM collector_cursors WHERE symbol=?',(symbol,)).fetchone()
            start=datetime.fromisoformat(row[0]) if row else end-timedelta(days=1)
            # Overlap catches late corrections; cursor advances only after durable download.
            start=min(start,end)-timedelta(minutes=5)
            download(self.path,self.provider,symbol,start,end,refresh=True,now=self.now(),stop=self.stop_event)
            if self.stop_event.is_set():
                return
            with connect(self.path) as c:
                c.execute('INSERT INTO collector_cursors VALUES (?,?) ON CONFLICT(symbol) '
                          'DO UPDATE SET cursor=excluded.cursor',(symbol,stamp(end)))

    def cycle(self):
        if self.failed.is_set():
            raise DataError("Collector rejected a bar or storage failed; repair before restarting.")
        with connect(self.path,readonly=True) as c:
            symbols=tuple(active_symbols(c))
        if len(symbols)>30:
            raise DataError("Basic streaming capacity exceeded.")
        day=self.now().astimezone(NEW_YORK).date()
        if day != self.calendar_day:
            refresh_assets(self.path,self.provider,now=self.now())
        require_eligible(self.path,symbols,now=self.now())
        if symbols != self.symbols or (symbols and (self.thread is None or not self.thread.is_alive())):
            self.start_stream(symbols)
        day=self.now().astimezone(NEW_YORK).date()
        if day != self.calendar_day:
            sync_calendar(self.path,self.provider,day-timedelta(days=7),day+timedelta(days=7))
            self.calendar_day=day
        self.repair(symbols)
        with connect(self.path) as c:
            stale=session_at(c,self.now())=='regular' and (self.last_bar is None or self.now()-self.last_bar>timedelta(minutes=3))
            worker_status(c,'stream_unverified' if stale else 'running',
                          stamp(self.last_bar) if self.last_bar else 'awaiting_stream_data')

    def run(self,stop=None):
        stop=stop or threading.Event()
        self.stop_event=stop
        with collector_lock(self.path):
            delay=5
            final_status='stopped'
            try:
                while not stop.is_set():
                    try:
                        self.cycle()
                        delay=5
                        stop.wait(60)
                    except TransientDataError:
                        logger.warning('collector_reconnecting')
                        with connect(self.path) as c: worker_status(c,'reconnecting')
                        stop.wait(delay)
                        delay=min(60,delay*2)
            except Exception:
                final_status='failed'
                raise
            finally:
                try:
                    self.stop_stream()
                except Exception:
                    final_status='failed'
                    raise
                finally:
                    with connect(self.path) as c:
                        worker_status(c,'failed' if self.failed.is_set() else final_status)
