"""Day-sized SDK downloads with atomic persistence and resumable cursors."""
from datetime import UTC, datetime, timedelta
import hashlib
import json
from app.market_data.models import dataset, stamp, utc
from app.storage.db import connect, validate_symbol
from app.storage.market import save_bars


def historical_cutoff(now=None):
    return (utc(now or datetime.now(UTC)) - timedelta(minutes=16)).replace(second=0, microsecond=0)


def download(path, provider, symbol, start, end, feed="iex", adjustment="raw", *, refresh=False, now=None, stop=None):
    symbol = validate_symbol(symbol)
    dataset(feed, adjustment)
    start, end = utc(start), utc(end)
    if start >= end or end > historical_cutoff(now) or start.year < 2016:
        raise ValueError("Use a nonempty range since 2016 ending at least 16 minutes ago.")
    identity = (symbol, feed, adjustment, stamp(start), stamp(end))
    job = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    with connect(path) as conn:
        conn.execute("INSERT OR IGNORE INTO downloads VALUES (?,?,?,?,?,?,?,?,?)",
                     (job, *identity, stamp(start), "pending", stamp(datetime.now(UTC))))
        if refresh:
            conn.execute("UPDATE downloads SET cursor=start,status='pending' WHERE id=?", (job,))
        cursor = datetime.fromisoformat(conn.execute("SELECT cursor FROM downloads WHERE id=?", (job,)).fetchone()[0])
    while cursor < end:
        if stop is not None and stop.is_set():
            return job
        chunk_end = min(cursor + timedelta(days=1), end)
        bars = provider.bars(symbol, cursor, chunk_end, feed, adjustment)
        if any(b.symbol != symbol or not cursor <= b.timestamp < chunk_end for b in bars):
            raise ValueError("Provider returned bars outside the requested chunk.")
        with connect(path) as conn:
            save_bars(conn, bars, feed, adjustment)
            conn.execute("UPDATE downloads SET cursor=?,status=?,updated_at=? WHERE id=?",
                         (stamp(chunk_end), "complete" if chunk_end == end else "running", stamp(datetime.now(UTC)), job))
        cursor = chunk_end
    return job
