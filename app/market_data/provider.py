"""Alpaca SDK reads behind an exact HTTPS GET allowlist and bounded retries."""
from datetime import timedelta
import logging
import threading
import time
from urllib.parse import urlsplit

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetCalendarRequest
from requests.adapters import HTTPAdapter
from requests.exceptions import RequestException

from app.config import PAPER_BASE_URL, load_settings
from app.market_data.models import Bar, dataset, utc

logger = logging.getLogger(__name__)


class DataError(Exception):
    """Sanitized market-data error, safe for CLI and dashboard."""


class TransientDataError(DataError):
    pass


class ReadAdapter(HTTPAdapter):
    """One limiter per provider, including SDK pagination. Never follow redirects."""
    def __init__(self, paths, *, wait=time.sleep, monotonic=time.monotonic):
        super().__init__()
        self.paths = frozenset(paths)
        self.wait, self.monotonic = wait, monotonic
        self.last = None
        self.lock = threading.Lock()

    def send(self, request, **kwargs):
        url = urlsplit(request.url)
        if request.method != "GET" or f"{url.scheme}://{url.netloc}{url.path}" not in self.paths or url.fragment:
            raise DataError("Blocked unexpected market-data request.")
        kwargs["timeout"] = (3.05, 15)
        with self.lock:
            for attempt in range(4):
                if self.last is not None:
                    self.wait(max(0, 0.5 - (self.monotonic() - self.last)))
                self.last = self.monotonic()
                try:
                    response = super().send(request, **kwargs)
                except RequestException:
                    response = None
                if response is not None and response.status_code == 200:
                    return response
                status = response.status_code if response is not None else 0
                retry_after = 0
                if response is not None:
                    try:
                        retry_after = min(60, max(0, float(response.headers.get("Retry-After", 0))))
                    except ValueError:
                        pass
                    response.close()
                if status not in {0, 429, 500, 502, 503, 504}:
                    raise DataError(f"Market-data read denied or invalid (HTTP {status}).")
                if attempt < 3:
                    self.wait(max(retry_after, 2 ** attempt))
            raise TransientDataError("Market-data connection unavailable after bounded retries.")


class Provider:
    def __init__(self):
        # Reject live/conflicting configuration before constructing either client.
        settings = load_settings()
        self.data = StockHistoricalDataClient(settings.api_key, settings.secret_key)
        self.reference = TradingClient(settings.api_key, settings.secret_key, paper=True,
                                       url_override=PAPER_BASE_URL)
        self._adapter = ReadAdapter({"https://data.alpaca.markets/v2/stocks/bars",
                                     f"{PAPER_BASE_URL}/v2/calendar", f"{PAPER_BASE_URL}/v2/assets"})
        for client in (self.data, self.reference):
            client._session.trust_env = False
            for scheme in ("https://", "http://"):
                client._session.mount(scheme, self._adapter)

    def close(self):
        self.data._session.close()
        self.reference._session.close()

    def bars(self, symbol, start, end, feed, adjustment):
        dataset(feed, adjustment)
        try:
            result = self.data.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=[symbol], start=utc(start), end=utc(end)-timedelta(microseconds=1),
                timeframe=TimeFrame.Minute, feed=DataFeed(feed), adjustment=Adjustment(adjustment),
                asof="-"))  # Stable ticker identity; no implicit historical symbol remapping.
            bars = [Bar.from_sdk(b) for b in result.data.get(symbol, [])]
            if any(b.symbol != symbol or not start <= b.timestamp < end for b in bars):
                raise ValueError("Unexpected bar range.")
            return bars
        except DataError:
            raise
        except Exception:
            raise DataError("Invalid or incomplete historical response.") from None

    def calendar(self, start, end):
        try:
            return self.reference.get_calendar(GetCalendarRequest(start=start, end=end))
        except DataError:
            raise
        except Exception:
            raise DataError("Invalid calendar response.") from None

    def assets(self):
        try:
            return self.reference.get_all_assets()
        except DataError:
            raise
        except Exception:
            raise DataError("Invalid asset response.") from None
