"""Local, read-only view of an Alpaca paper account."""

from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import streamlit as st

from app.brokers.alpaca import BrokerError, PaperBroker, Snapshot
from app.config import ConfigError, load_settings
from app.logging_setup import configure_logging


SEOUL = ZoneInfo("Asia/Seoul")
NEW_YORK = ZoneInfo("America/New_York")


def local_time(instant: datetime, zone: ZoneInfo) -> str:
    return instant.astimezone(zone).strftime("%Y-%m-%d %H:%M:%S %Z")


def dollars(amount: Decimal | None) -> str:
    return "Unavailable" if amount is None else f"${amount:,.2f}"


def show_snapshot(snapshot: Snapshot) -> None:
    account = snapshot.account
    st.success("Connected to Alpaca paper trading")
    st.caption(f"Account status · {account.status}")
    equity, cash, buying_power = st.columns(3)
    equity.metric("Account equity", dollars(account.equity))
    cash.metric(
        "Cash balance",
        dollars(account.cash),
        help="Cash as reported by Alpaca. Settlement is unverified.",
    )
    buying_power.metric(
        "Broker buying power",
        dollars(account.buying_power),
        help=(
            "Alpaca may include margin in this figure. Cash-only trading "
            "requires a separate settled-cash check."
        ),
    )

    clock = snapshot.clock
    st.subheader("Market clock")
    st.metric("US regular session", "Open" if clock.is_open else "Closed")
    events = (
        ("As of", clock.timestamp),
        ("Next open", clock.next_open),
        ("Next close", clock.next_close),
    )
    st.table(
        [
            {
                "Broker time": label,
                "New York": local_time(instant, NEW_YORK),
                "Seoul": local_time(instant, SEOUL),
            }
            for label, instant in events
        ]
    )

    st.subheader("Open positions")
    if not snapshot.positions:
        st.write("No open positions.")
        return
    st.dataframe(
        [
            {
                "Symbol": position.symbol,
                "Side": position.side,
                "Quantity": format(position.quantity, "f"),
                "Market value (USD)": dollars(position.market_value),
            }
            for position in snapshot.positions
        ],
        hide_index=True,
    )


def main() -> None:
    st.set_page_config(page_title="Paper account", layout="wide")
    configure_logging()
    st.title("Paper account")
    st.caption("Read-only · Alpaca")
    # Streamlit reruns the entire script when the button is clicked.
    st.button("Refresh snapshot")
    now = datetime.now(UTC)
    st.caption(f"Refreshed · {local_time(now, SEOUL)} · {local_time(now, NEW_YORK)}")

    try:
        settings = load_settings()
        snapshot = PaperBroker(settings).snapshot()
    except ConfigError as error:
        st.warning(f"Paper account disconnected. {error}")
        return
    except BrokerError as error:
        st.error(f"Paper account unavailable. {error}")
        return

    show_snapshot(snapshot)


if __name__ == "__main__":
    main()
