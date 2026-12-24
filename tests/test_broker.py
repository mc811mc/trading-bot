"""Exercise the real Alpaca SDK and intercept requests before the network."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest
from alpaca.trading.client import TradingClient
from requests import Request, Response
from requests.adapters import HTTPAdapter
from requests.exceptions import ConnectTimeout

from app.brokers.alpaca import Account, BrokerError, PaperBroker, Position, _PaperReadAdapter
from app.config import Settings

PAPER_API = "https://paper-api.alpaca.markets/v2"


def reply(payload, status=200):
    response = Response()
    response.status_code = status
    response.headers["Content-Type"] = "application/json"
    response._content = json.dumps(payload).encode()
    response._content_consumed = True
    return response


@pytest.fixture
def payloads():
    return {
        "account": {
            "id": "19399133-f131-42db-a0ed-fa3d42ce37e1",
            "account_number": "fixture-account-number",
            "status": "ACTIVE",
            "currency": "USD",
            "cash": "9973.90",
            "equity": "10000.01",
            "buying_power": "19947.80",
        },
        "positions": [
            {
                "asset_id": "a7a5a242-e6d1-4617-abef-34a0259181c0",
                "symbol": "AAPL",
                "exchange": "NASDAQ",
                "asset_class": "us_equity",
                "qty": "0.125",
                "side": "long",
                "avg_entry_price": "208.80",
                "market_value": "26.11",
                "cost_basis": "26.10",
            }
        ],
        "clock": {
            "is_open": True,
            "timestamp": "2025-11-28T11:30:00-05:00",
            "next_open": "2025-12-01T09:30:00-05:00",
            "next_close": "2025-11-28T13:00:00-05:00",
        },
    }


@pytest.fixture
def wire(monkeypatch, payloads):
    def fake_response(request, **kwargs):
        resource = request.url.rsplit("/", 1)[1]
        return reply(payloads[resource])

    send = Mock(side_effect=fake_response)
    monkeypatch.setattr(HTTPAdapter, "send", send)
    return send


@pytest.fixture
def broker():
    return PaperBroker(Settings(api_key="fixture-key", secret_key="fixture-secret"))


def test_snapshot_uses_three_paper_gets_with_timeouts(broker, wire):
    with patch("app.brokers.alpaca.TradingClient", wraps=TradingClient) as client_factory:
        result = broker.snapshot()
    assert client_factory.call_args.kwargs["paper"] is True
    assert client_factory.call_args.kwargs["url_override"] == "https://paper-api.alpaca.markets"
    assert result.account == Account(
        "ACTIVE", "USD", Decimal("10000.01"), Decimal("9973.90"), Decimal("19947.80")
    )
    assert result.positions == (
        Position("AAPL", "long", Decimal("0.125"), Decimal("26.11")),
    )
    assert result.clock.is_open
    assert result.clock.timestamp == datetime(2025, 11, 28, 16, 30, tzinfo=UTC)
    assert result.clock.next_open == datetime(2025, 12, 1, 14, 30, tzinfo=UTC)
    assert result.clock.next_close == datetime(2025, 11, 28, 18, tzinfo=UTC)
    assert [c.args[0].url for c in wire.call_args_list] == [
        f"{PAPER_API}/account", f"{PAPER_API}/positions", f"{PAPER_API}/clock"
    ]
    for call in wire.call_args_list:
        assert call.args[0].method == "GET"
        assert call.kwargs["timeout"] == (3.05, 10)
        assert call.kwargs["verify"]


def test_unreported_optional_values_stay_unknown(broker, wire, payloads):
    del payloads["account"]["buying_power"]
    del payloads["positions"][0]["market_value"]
    result = broker.snapshot()
    assert result.account.buying_power is None
    assert result.positions[0].market_value is None


def test_flat_account_when_regular_session_is_closed(broker, wire, payloads):
    payloads["positions"] = []
    payloads["clock"]["is_open"] = False
    result = broker.snapshot()
    assert result.positions == ()
    assert result.clock.is_open is False


@pytest.mark.parametrize(
    ("endpoint", "field", "value"),
    [
        ("account", "equity", None),
        ("account", "cash", "NaN"),
        ("account", "buying_power", "Infinity"),
        ("account", "currency", "EUR"),
        ("clock", "next_open", "2025-12-01T09:30:00"),
        ("clock", "timestamp", "malformed"),
    ],
)
def test_incomplete_or_invalid_snapshot_fails_closed(
    broker, wire, payloads, endpoint, field, value
):
    payloads[endpoint][field] = value
    with pytest.raises(BrokerError):
        broker.snapshot()


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (302, "HTTP 302"),
        (401, "denied access"),
        (403, "denied access"),
        (429, "rate limit"),
        (503, "HTTP 503"),
    ],
)
def test_http_failure_discards_partial_results_and_hides_body(
    broker, wire, payloads, caplog, status, message
):
    wire.side_effect = [
        reply(payloads["account"]), reply({"message": "fixture-secret"}, status)
    ]
    with pytest.raises(BrokerError, match=message) as error:
        broker.snapshot()
    assert wire.call_count == 2
    assert "fixture-secret" not in str(error.value) + caplog.text
    assert "fixture-account-number" not in caplog.text


def test_network_failure_hides_raw_exception(broker, wire, caplog):
    wire.side_effect = ConnectTimeout("fixture-secret")
    with pytest.raises(BrokerError, match="connection failed") as error:
        broker.snapshot()
    assert "fixture-secret" not in str(error.value) + caplog.text
    assert wire.call_count == 1


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", "https://api.alpaca.markets/v2/account"),
        ("GET", f"{PAPER_API}/unexpected"),
        ("PATCH", f"{PAPER_API}/account"),
    ],
)
def test_unexpected_requests_are_blocked_before_transport(wire, method, url):
    prepared = Request(method, url).prepare()
    with pytest.raises(BrokerError, match="blocked"):
        _PaperReadAdapter().send(prepared)
    wire.assert_not_called()
