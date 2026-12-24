# Quantbot · Paper account and market data

Phase 1 provides a read-only Alpaca paper account dashboard. Phase 2 adds SQLite market-data storage, resumable history, an independent IEX collector, calendar/session handling, quality checks and CSV exports. Phase 3 is not authorized. See [PROGRESS.md](PROGRESS.md) for separate implementation, authenticated-access and stored-coverage evidence.

Quantbot is a local, read-only dashboard for your Alpaca paper account. Open it or click **Refresh snapshot** to read account status, equity, cash, broker buying power, open positions and the US regular-session clock. It shows the broker timestamp and next open and close in both Seoul and New York. You can run all tests before configuring an account.

## Run on this Mac

Open Terminal in the project directory. If you are using the checkout where Phase 1 was built, the Python 3.12 environment and dependencies are already installed. Start here:

```sh
cd /Users/minhocho/Github/trading-bot
source .venv/bin/activate
python --version
python -m pytest -q
```

### Set up a fresh checkout

For a fresh installation, install Python 3.12 first. On a Mac with Homebrew, use the commands below from the repository root. A virtual environment gives this project its own interpreter and packages. Activating it selects that interpreter in the current terminal. [Python virtual environments](https://docs.python.org/3.12/library/venv.html) · [Homebrew Python 3.12](https://formulae.brew.sh/formula/python@3.12)

```sh
brew install python@3.12
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m pip check
python -m pytest -q
```

On Linux with Python 3.12 installed, start with the second command. The editable installation makes the application package available to Streamlit while you work on the source. The `test` extra installs pytest.

### Connect your paper account

1. In Alpaca, select your **paper** account. For a clean $10,000 evaluation baseline, choose that starting balance when creating a separate paper account. Quantbot reads the actual balance and never changes it. Generate the key ID and secret for the selected paper account. [Alpaca paper account setup](https://docs.alpaca.markets/us/docs/paper-trading)
2. Run the commands below from the repository root. They create a private file and preserve an existing copy. Replace the two placeholder values in your editor. Leave the paper URL as supplied. Keep the credentials on your machine.

```sh
umask 077
cp -n .env.example .env
chmod 600 .env
nano .env
```

In nano, save with **Ctrl+O**, press **Enter**, then exit with **Ctrl+X**. The application reads `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY` on each refresh. Exported credentials take precedence over values in the local file. The only accepted trading base URL is `https://paper-api.alpaca.markets`. A conflicting endpoint in either source blocks the connection, even if the other source points to paper.

### Start the dashboard

```sh
source .venv/bin/activate
python -m streamlit run dashboard/main.py
```

Open [the local dashboard](http://127.0.0.1:8501) in your browser, or use the local port printed in Terminal. Leave Terminal running while you use it. Stop the server with **Ctrl+C**. The project configuration binds Streamlit to the loopback address on your computer.

Check that the dashboard says **Connected to Alpaca paper trading**. Compare equity, cash and positions with the same paper account in Alpaca. An empty positions table is normal for a new account. Prices can move between reads. Refresh explicitly whenever you need a new snapshot.

## Use market data

Open **Market Data** in the Streamlit sidebar. This page can inspect local data without credentials. Downloads and provider validation use your local paper credentials only when explicitly requested. It displays feed/adjustment-specific coverage, quality, session-aligned bars and CSV export. The collector runs separately from the dashboard.

```sh
python -m app.market_data.cli init
python -m app.market_data.cli validate-assets
python -m app.market_data.cli download --symbol SPY --start 2026-11-27T00:00:00Z --end 2026-11-28T00:00:00Z
python -m app.market_data.cli coverage
```

To collect IEX minute bars continuously, run this in a separate terminal with the environment activated:

```sh
python -m app.market_data.cli collect
```

Press Ctrl+C to stop. Restarting resumes historical repair from persisted cursors. Historical requests end at least 16 minutes before now; IEX streaming supplies recent bars. IEX is one-exchange coverage. A completed download does not guarantee gap-free data. SIP history and adjustment types remain separate. No paid subscription is enabled.

Read the [Phase 2 operations guide](docs/PHASE_2_OPERATIONS.md) for date ranges, download resumption, sessions, watchlists, CSV export, quality interpretation, backups and recovery. Runtime data and exports live under ignored `data/`; never commit them.

## Interpreting the account display

- **Equity** is the account value reported by Alpaca. **Cash balance** is the broker's cash figure. **Broker buying power** may include margin. Settlement remains unverified in Phase 1. Future purchases require a separate settled-cash check.
- **US regular session** follows Alpaca's clock. Its next-open and next-close values account for the exchange schedule. Seoul and New York dates can differ. New York switches between EST and EDT. Extended-hours eligibility will need a separate calendar and instrument checks.
- The dashboard shows all positions returned by the broker so you can see existing exposure, including holdings outside the research universe. Missing optional values appear as **Unavailable**. A failed refresh clears the account view.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| Missing credential or disconnected status | Launch from the repository root and check that both placeholders in the private file have been replaced. Check for old exported settings in your shell configuration. |
| Rejected endpoint or paper mode | Use the example paper URL. The app also checks `ALPACA_BASE_URL`, `ALPACA_API_BASE_URL`, `ALPACA_TRADING_BASE_URL`, `ALPACA_PAPER` and `APCA_PAPER` for conflicting settings. |
| Alpaca denied access | Check that the key pair belongs to the selected paper account. |
| Rate limit or connection error | Wait before refreshing. Check connectivity and Alpaca's service status. [Alpaca status](https://status.alpaca.markets/) |
| Module missing | Activate the project's environment and run `python -m pip install -e '.[test]'` from the repository root. |

The terminal receives JSON application events with UTC timestamps, severity, component and event name. These events contain no account payloads or credentials. Tests use mock HTTP responses and block outbound socket connections. GitHub Actions runs the suite on Python 3.12 on pushes and pull requests.

## Project layout

| Location | Purpose |
| --- | --- |
| `app/config.py`, `app/logging_setup.py` | Validate paper configuration and format operational events. |
| `app/brokers/alpaca.py` | Read three Alpaca endpoints and convert balances to decimal numbers and timestamps to UTC. |
| `dashboard/main.py`, `.streamlit/config.toml` | Present the latest complete snapshot locally. |
| `tests/`, `.github/workflows/tests.yml` | Verify the broker, configuration and dashboard offline. |
| `app/market_data/`, `app/storage/` | Historical downloads, independent collector, provider validation, calendars, aggregation, quality and SQLite. |
| `dashboard/market_data.py`, `dashboard/pages/` | Local data management and CSV export. |
| Strategy/risk/execution/AI packages, `backtests/`, `scripts/` | Reserved for later phases. |

Account snapshots stay in memory; Phase 2 market data persists in SQLite. The broker reads the three endpoints sequentially. Its transport allows only the three exact paper GET requests, with connection and read timeouts. The SDK exposes its HTTP session through a private attribute, so the SDK version is pinned and transport tests must pass before upgrading it. Alpaca documents the read calls and the paper client selection. [Trading client](https://alpaca.markets/sdks/python/api_reference/trading/trading-client.html) · [Account](https://alpaca.markets/sdks/python/api_reference/trading/account.html) · [Positions](https://alpaca.markets/sdks/python/api_reference/trading/positions.html) · [Clock](https://alpaca.markets/sdks/python/api_reference/trading/clock.html)

For configuration, file inventory and verification results, see [PROGRESS.md](PROGRESS.md). The permanent trading constraints are in [AGENTS.md](AGENTS.md). Future phase deliverables and unresolved design decisions are in [docs/ROADMAP.md](docs/ROADMAP.md).
