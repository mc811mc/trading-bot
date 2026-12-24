from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.brokers.alpaca import Account, BrokerError, MarketClock, Position, Snapshot
from app.config import ConfigError


DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard" / "main.py"


def paper_snapshot() -> Snapshot:
    return Snapshot(
        account=Account(
            status="ACTIVE",
            currency="USD",
            equity=Decimal("10000.01"),
            cash=Decimal("8749.99"),
            buying_power=Decimal("17499.98"),
        ),
        positions=(
            Position(symbol="SPY", side="long", quantity=Decimal("1.125"), market_value=None),
        ),
        clock=MarketClock(
            timestamp=datetime(2025, 3, 7, 21, 1, tzinfo=UTC),
            is_open=False,
            next_open=datetime(2025, 3, 10, 13, 30, tzinfo=UTC),
            next_close=datetime(2025, 3, 10, 20, tzinfo=UTC),
        ),
    )


def test_connected_dashboard_displays_broker_data_and_isolates_refresh_failure():
    with patch("app.config.load_settings"), patch("app.brokers.alpaca.PaperBroker") as paper:
        read = paper.return_value.snapshot
        read.side_effect = [paper_snapshot(), BrokerError("Check connectivity and refresh.")]
        app = AppTest.from_file(str(DASHBOARD), default_timeout=10).run()
        assert not app.exception
        assert "Connected" in app.success[0].value
        assert {metric.label: metric.value for metric in app.metric} == {
            "Account equity": "$10,000.01",
            "Cash balance": "$8,749.99",
            "Broker buying power": "$17,499.98",
            "US regular session": "Closed",
        }
        hours = app.table[0].value
        assert list(hours["Broker time"]) == ["As of", "Next open", "Next close"]
        assert hours.iloc[0]["New York"] == "2025-03-07 16:01:00 EST"
        assert hours.iloc[1]["New York"] == "2025-03-10 09:30:00 EDT"
        assert hours.iloc[1]["Seoul"] == "2025-03-10 22:30:00 KST"
        assert app.dataframe[0].value.iloc[0].to_dict() == {
            "Symbol": "SPY",
            "Side": "long",
            "Quantity": "1.125",
            "Market value (USD)": "Unavailable",
        }

        app.button[0].click().run()
        assert not app.exception
        assert read.call_count == 2
        assert "unavailable" in app.error[0].value
        assert not app.metric and not app.dataframe and not app.success


def test_empty_account_displays_no_positions_and_handles_missing_buying_power():
    snapshot = paper_snapshot()
    with patch("app.config.load_settings"), patch("app.brokers.alpaca.PaperBroker") as paper:
        paper.return_value.snapshot.return_value = replace(
            snapshot,
            account=replace(snapshot.account, buying_power=None),
            positions=(),
            clock=replace(snapshot.clock, is_open=True),
        )
        app = AppTest.from_file(str(DASHBOARD), default_timeout=10).run()
        assert not app.exception
        metrics = {item.label: item.value for item in app.metric}
        assert metrics["Broker buying power"] == "Unavailable"
        assert metrics["US regular session"] == "Open"
        assert any(item.value == "No open positions." for item in app.markdown)


def test_invalid_configuration_never_constructs_broker():
    with (
        patch("app.config.load_settings", side_effect=ConfigError("Check local configuration.")),
        patch("app.brokers.alpaca.PaperBroker") as paper,
    ):
        app = AppTest.from_file(str(DASHBOARD), default_timeout=10).run()
        paper.assert_not_called()
        assert not app.exception
        assert "disconnected" in app.warning[0].value
        assert not app.metric and not app.dataframe and not app.success
