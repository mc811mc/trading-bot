"""Validated, feed-specific minute bars. No synthetic price data."""
from dataclasses import dataclass
from datetime import UTC, datetime
import math

from app.storage.db import validate_symbol


def utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required.")
    return value.astimezone(UTC)


def stamp(value: datetime) -> str:
    return utc(value).isoformat(timespec="microseconds")


def dataset(feed: str, adjustment: str) -> None:
    if feed not in {"iex", "sip"} or adjustment not in {"raw", "split", "dividend", "all"}:
        raise ValueError("Unsupported feed or adjustment.")


@dataclass(frozen=True)
class Bar:
    symbol: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    trade_count: int
    vwap: float | None

    def __post_init__(self):
        object.__setattr__(self, "symbol", validate_symbol(self.symbol))
        object.__setattr__(self, "timestamp", utc(self.timestamp))
        if self.timestamp.second or self.timestamp.microsecond:
            raise ValueError("Minute bars must be minute aligned.")
        values = (self.open, self.high, self.low, self.close, self.volume)
        if not all(math.isfinite(v) for v in values):
            raise ValueError("Non-finite bar value.")
        if self.low <= 0 or self.high < max(self.open, self.close, self.low) or self.low > min(self.open, self.close):
            raise ValueError("Invalid OHLC prices.")
        if self.volume < 0 or self.trade_count < 0 or int(self.trade_count) != self.trade_count:
            raise ValueError("Invalid bar counts.")
        if self.vwap is not None and (not math.isfinite(self.vwap) or self.vwap <= 0):
            raise ValueError("Invalid VWAP.")

    @classmethod
    def from_sdk(cls, bar):
        return cls(bar.symbol, bar.timestamp, bar.open, bar.high, bar.low,
                   bar.close, bar.volume, bar.trade_count, bar.vwap)
