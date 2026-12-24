"""Read-only USD paper account snapshots from Alpaca."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from alpaca.trading.client import TradingClient
from requests import PreparedRequest, Response
from requests.adapters import HTTPAdapter
from requests.exceptions import RequestException

from app.config import PAPER_BASE_URL, Settings

logger = logging.getLogger(__name__)
_READ_URLS = frozenset(
    f"{PAPER_BASE_URL}/v2/{resource}" for resource in ("account", "positions", "clock")
)


class BrokerError(Exception):
    """Safe, user-facing explanation of a failed paper account refresh."""


class _PaperReadAdapter(HTTPAdapter):
    def send(self, request: PreparedRequest, **kwargs) -> Response:
        if request.method != "GET" or request.url not in _READ_URLS:
            raise BrokerError("The paper client blocked an unexpected request.")
        kwargs["timeout"] = (3.05, 10)  # Connect timeout and read inactivity timeout, in seconds.
        response = super().send(request, **kwargs)
        if response.status_code == 200:
            return response
        response.close()
        if response.status_code in (401, 403):
            raise BrokerError("Alpaca denied access. Check the paper account credentials.")
        if response.status_code == 429:
            raise BrokerError("Alpaca's rate limit was reached. Wait before refreshing.")
        # A redirect could otherwise forward the SDK's custom authentication headers.
        raise BrokerError(f"The paper endpoint returned HTTP {response.status_code}.")


@dataclass(frozen=True)
class Account:
    status: str
    currency: str
    equity: Decimal
    cash: Decimal
    buying_power: Decimal | None


@dataclass(frozen=True)
class Position:
    symbol: str
    side: str
    quantity: Decimal
    market_value: Decimal | None


@dataclass(frozen=True)
class MarketClock:
    timestamp: datetime
    is_open: bool
    next_open: datetime
    next_close: datetime


@dataclass(frozen=True)
class Snapshot:
    account: Account
    positions: tuple[Position, ...]
    clock: MarketClock


def _amount(value: str | None) -> Decimal:
    if value is None:
        raise BrokerError("Alpaca omitted a required balance or quantity.")
    number = Decimal(value)
    if not number.is_finite():
        raise BrokerError("Alpaca returned an invalid balance or quantity.")
    return number


def _optional_amount(value: str | None) -> Decimal | None:
    return None if value is None else _amount(value)


def _utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise BrokerError("Alpaca returned a clock timestamp without a time zone.")
    return value.astimezone(UTC)


class PaperBroker:
    def __init__(self, settings: Settings):
        self._settings = settings

    def snapshot(self) -> Snapshot:
        """Read all three endpoints. Publish a snapshot only after every read succeeds."""
        try:
            client = TradingClient(
                api_key=self._settings.api_key,
                secret_key=self._settings.secret_key,
                paper=True,
                url_override=PAPER_BASE_URL,
            )
            # Alpaca-py has no public transport/timeout option. The mock HTTP tests
            # exercise this session integration when the pinned SDK is updated.
            with client._session as session:
                session.mount("http://", _PaperReadAdapter())
                session.mount("https://", _PaperReadAdapter())
                result = self._read(client)
        except BrokerError:
            logger.warning("paper_snapshot_rejected")
            raise
        except RequestException:
            logger.warning("paper_connection_failed")
            raise BrokerError(
                "The paper connection failed. Check connectivity and refresh."
            ) from None
        except Exception:
            # SDK validation errors can include the entire raw account response.
            logger.warning("paper_snapshot_unavailable")
            raise BrokerError("The paper snapshot is unavailable or incomplete.") from None
        logger.info("paper_snapshot_received")
        return result

    @staticmethod
    def _read(client: TradingClient) -> Snapshot:
        raw_account = client.get_account()
        if raw_account.currency != "USD":
            raise BrokerError("This dashboard requires a USD-denominated paper account.")
        account = Account(
            status=raw_account.status.value,
            currency=raw_account.currency,
            equity=_amount(raw_account.equity),
            cash=_amount(raw_account.cash),
            buying_power=_optional_amount(raw_account.buying_power),
        )
        positions = tuple(
            Position(
                symbol=position.symbol,
                side=position.side.value,
                quantity=_amount(position.qty),
                market_value=_optional_amount(position.market_value),
            )
            for position in client.get_all_positions()
        )
        raw_clock = client.get_clock()
        clock = MarketClock(
            timestamp=_utc(raw_clock.timestamp),
            is_open=raw_clock.is_open,
            next_open=_utc(raw_clock.next_open),
            next_close=_utc(raw_clock.next_close),
        )
        return Snapshot(account=account, positions=positions, clock=clock)
