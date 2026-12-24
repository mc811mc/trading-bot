"""Transactional bars, resumable jobs, session metadata and worker state."""
from datetime import UTC, datetime
from app.market_data.models import Bar, dataset, stamp

SCHEMA = (
    "CREATE TABLE collector_cursors (symbol TEXT PRIMARY KEY, cursor TEXT NOT NULL)",
    """CREATE TABLE bars (symbol TEXT NOT NULL, feed TEXT NOT NULL,
    adjustment TEXT NOT NULL, timestamp TEXT NOT NULL, open REAL NOT NULL,
    high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL, volume REAL NOT NULL,
    trade_count INTEGER NOT NULL, vwap REAL, source TEXT NOT NULL, received_at TEXT NOT NULL,
    PRIMARY KEY(symbol,feed,adjustment,timestamp))""",
    """CREATE TABLE downloads (id TEXT PRIMARY KEY, symbol TEXT NOT NULL, feed TEXT NOT NULL,
    adjustment TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, cursor TEXT NOT NULL,
    status TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE sessions (day TEXT PRIMARY KEY, open TEXT, close TEXT,
    extended_open TEXT, extended_close TEXT, fetched_at TEXT NOT NULL)""",
    """CREATE TABLE assets (symbol TEXT PRIMARY KEY, eligible INTEGER NOT NULL,
    reason TEXT NOT NULL, checked_at TEXT NOT NULL)""",
    """CREATE TABLE worker (name TEXT PRIMARY KEY, status TEXT NOT NULL,
    heartbeat TEXT NOT NULL, detail TEXT NOT NULL)""",
)


def save_bars(connection, bars, feed="iex", adjustment="raw", source="historical"):
    dataset(feed, adjustment)
    if source not in {"historical", "stream"} or (source == "stream" and (feed, adjustment) != ("iex", "raw")):
        raise ValueError("Invalid bar provenance.")
    now = stamp(datetime.now(UTC))
    rows = [(b.symbol, feed, adjustment, stamp(b.timestamp), b.open, b.high, b.low,
             b.close, b.volume, b.trade_count, b.vwap, source, now) for b in bars]
    # Historical repair is authoritative. A delayed stream callback must not undo it.
    connection.executemany("""INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(symbol,feed,adjustment,timestamp) DO UPDATE SET
        open=excluded.open,high=excluded.high,low=excluded.low,close=excluded.close,
        volume=excluded.volume,trade_count=excluded.trade_count,vwap=excluded.vwap,
        source=excluded.source,received_at=excluded.received_at
        WHERE excluded.source='historical' OR bars.source='stream'""", rows)


def read_bars(connection, symbol, start, end, feed="iex", adjustment="raw"):
    dataset(feed, adjustment)
    return [dict(r) for r in connection.execute(
        "SELECT * FROM bars WHERE symbol=? AND feed=? AND adjustment=? AND timestamp>=? "
        "AND timestamp<? ORDER BY timestamp", (symbol, feed, adjustment, stamp(start), stamp(end)))]


def coverage(connection):
    return [dict(r) for r in connection.execute("""SELECT symbol,feed,adjustment,COUNT(*) AS bars,
        MIN(timestamp) AS first_bar, MAX(timestamp) AS last_bar FROM bars
        GROUP BY symbol,feed,adjustment ORDER BY symbol,feed,adjustment""")]


def worker_status(connection, status, detail=""):
    connection.execute("INSERT INTO worker VALUES ('collector',?,?,?) ON CONFLICT(name) DO UPDATE SET "
                       "status=excluded.status,heartbeat=excluded.heartbeat,detail=excluded.detail",
                       (status, stamp(datetime.now(UTC)), detail))
