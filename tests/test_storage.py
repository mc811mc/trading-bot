from concurrent.futures import ThreadPoolExecutor

import pytest

from app.storage.db import (
    DEFAULT_SYMBOLS, active_symbols, connect, initialize, remove_symbol, set_symbol, watchlist,
)


def test_initialization_and_watchlist_persist(tmp_path):
    path = tmp_path / "market.sqlite"
    initialize(path)
    with connect(path) as connection:
        assert set(active_symbols(connection)) == set(DEFAULT_SYMBOLS)
        set_symbol(connection, " aapl ", False)
    initialize(path)
    with connect(path) as connection:
        assert "AAPL" not in active_symbols(connection)
        remove_symbol(connection, "AAPL")
    initialize(path)
    with connect(path, readonly=True) as connection:
        assert len(watchlist(connection)) == 18
        assert connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == 2


def test_failed_transaction_rolls_back(tmp_path):
    path = tmp_path / "market.sqlite"
    initialize(path)
    with pytest.raises(RuntimeError):
        with connect(path) as connection:
            remove_symbol(connection, "SPY")
            raise RuntimeError("interrupted")
    with connect(path) as connection:
        assert "SPY" in active_symbols(connection)


def test_concurrent_capacity_enforcement(tmp_path):
    path = tmp_path / "market.sqlite"
    initialize(path, capacity=20)

    def add(symbol):
        try:
            with connect(path) as connection:
                set_symbol(connection, symbol)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(add, ["IBM", "ORCL"])) == 1
    with connect(path) as connection:
        assert len(active_symbols(connection)) == 20


def test_readonly_connection_prevents_writes(tmp_path):
    import sqlite3
    path = tmp_path / "market.sqlite"
    initialize(path)
    with connect(path, readonly=True) as connection:
        with pytest.raises(sqlite3.OperationalError):
            remove_symbol(connection, "SPY")


@pytest.mark.parametrize("symbol", ["BTC/USD", "AAPL; DROP TABLE watchlist", "", "123"])
def test_invalid_ticker_rejected(tmp_path, symbol):
    path = tmp_path / "market.sqlite"
    initialize(path)
    with connect(path) as connection:
        with pytest.raises(ValueError):
            set_symbol(connection, symbol)


def test_v1_migration_and_newer_schema_rejection(tmp_path):
    import sqlite3
    path=tmp_path/'legacy.sqlite3'
    with sqlite3.connect(path) as c:
        c.executescript('''CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,applied_at TEXT DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO schema_migrations(version) VALUES(1);
        CREATE TABLE watchlist(symbol TEXT PRIMARY KEY,enabled INTEGER,updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO watchlist(symbol,enabled) VALUES('SPY',1);
        CREATE TABLE settings(name TEXT PRIMARY KEY,value TEXT);
        INSERT INTO settings VALUES('capacity','30');''')
    initialize(path)
    with connect(path) as c:
        assert active_symbols(c)==['SPY']
        assert c.execute('SELECT count(*) FROM bars').fetchone()[0]==0
        c.execute('INSERT INTO schema_migrations(version) VALUES (99)')
    with pytest.raises(ValueError):initialize(path)


def test_free_plan_capacity_is_not_expandable(tmp_path):
    with pytest.raises(ValueError):initialize(tmp_path/'db',31)
