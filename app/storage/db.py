"""SQLite connections and transactional schema initialization for market data."""

import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_SYMBOLS = (
    "SPY", "QQQ", "IWM", "DIA", "NVDA", "AMD", "AVGO", "AAPL", "MSFT",
    "GOOGL", "META", "AMZN", "TSLA", "XLK", "XLF", "XLE", "SMH", "TLT", "GLD",
)


def validate_symbol(symbol: str) -> str:
    """Validate equity ticker syntax. Asset eligibility needs provider verification."""
    symbol = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z]{1,5}(?:[.-][A-Z])?", symbol):
        raise ValueError("Enter a US equity ticker using letters and an optional class suffix.")
    return symbol


@contextmanager
def connect(path: str | Path, *, readonly: bool = False):
    path = Path(path).resolve()
    if readonly:
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA busy_timeout=10000")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize(path: str | Path, capacity: int = 30) -> None:
    if not 1 <= capacity <= 30:
        raise ValueError("Subscription capacity must be between 1 and 30.")
    with connect(path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        version = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        if version is not None and version > 2:
            raise ValueError("Database schema is newer than this application.")
        if version is None:
            connection.execute(
                "CREATE TABLE watchlist (symbol TEXT PRIMARY KEY, enabled INTEGER NOT NULL "
                "CHECK(enabled IN (0,1)), updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )
            connection.execute(
                "CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            connection.executemany(
                "INSERT INTO watchlist(symbol,enabled) VALUES (?,?)",
                [(symbol, int(index < capacity)) for index, symbol in enumerate(DEFAULT_SYMBOLS)],
            )
            connection.execute("INSERT INTO schema_migrations(version) VALUES (1)")
        if version is None or version < 2:
            from app.storage.market import SCHEMA
            for statement in SCHEMA:
                connection.execute(statement)
            connection.execute("INSERT INTO schema_migrations(version) VALUES (2)")
        connection.execute("UPDATE watchlist SET updated_at=replace(updated_at,' ','T') || '+00:00' "
                           "WHERE instr(updated_at,'T')=0")
        connection.execute("UPDATE schema_migrations SET applied_at=replace(applied_at,' ','T') || '+00:00' "
                           "WHERE instr(applied_at,'T')=0")
        count = connection.execute("SELECT COUNT(*) FROM watchlist WHERE enabled=1").fetchone()[0]
        if count > capacity:
            raise ValueError("Disable excess watchlist symbols before lowering subscription capacity.")
        connection.execute(
            "INSERT INTO settings VALUES ('capacity',?) ON CONFLICT(name) "
            "DO UPDATE SET value=excluded.value", (str(capacity),)
        )


def watchlist(connection: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in connection.execute("SELECT * FROM watchlist ORDER BY symbol")]


def active_symbols(connection: sqlite3.Connection) -> list[str]:
    return [row[0] for row in connection.execute(
        "SELECT symbol FROM watchlist WHERE enabled=1 ORDER BY symbol"
    )]


def set_symbol(connection: sqlite3.Connection, symbol: str, active: bool = True) -> None:
    symbol = validate_symbol(symbol)
    if not isinstance(active, bool):
        raise ValueError("Monitoring state must be a boolean.")
    # Lock before checking capacity so concurrent UI requests cannot exceed it.
    connection.execute("BEGIN IMMEDIATE")
    capacity = int(connection.execute(
        "SELECT value FROM settings WHERE name='capacity'"
    ).fetchone()[0])
    count = connection.execute(
        "SELECT COUNT(*) FROM watchlist WHERE enabled=1 AND symbol<>?", (symbol,)
    ).fetchone()[0]
    if active and count >= capacity:
        raise ValueError("Streaming symbol capacity reached. Disable another symbol first.")
    connection.execute(
        "INSERT INTO watchlist(symbol,enabled,updated_at) VALUES (?,?,?) ON CONFLICT(symbol) "
        "DO UPDATE SET enabled=excluded.enabled,updated_at=excluded.updated_at",
        (symbol, int(active), datetime.now(UTC).isoformat()),
    )


def remove_symbol(connection: sqlite3.Connection, symbol: str) -> None:
    connection.execute("DELETE FROM watchlist WHERE symbol=?", (validate_symbol(symbol),))
