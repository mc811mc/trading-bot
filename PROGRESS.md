# Phase 1 progress · 2026-12-03

**Status:** Phase 1 implementation and local verification are complete. The owner’s authenticated paper-account check is pending. Phase 2 requires separate approval.

## Delivered

The repository began empty. A local Streamlit dashboard now reads your Alpaca paper account, open positions and regular-session clock on startup and on manual refresh. It displays equity, cash, broker buying power, fractional quantities, position values, account status and market status. Broker timestamps use UTC internally and appear in New York and Seoul time on screen.

The application validates configuration before building the Alpaca client. Its HTTP transport permits three exact GET requests to the HTTPS paper host. It rejects redirects, writes and unexpected URLs. Missing credentials, network failures, denied access, rate limits and incomplete responses produce a safe status message. A failed refresh discards the partial result. Operational logs use JSON and UTC and contain fixed event names.

## Files created

| Files | Purpose |
| --- | --- |
| `pyproject.toml`, `.env.example`, `.gitignore` | Package metadata, runtime and test dependencies, local credential template and Git exclusions. |
| `app/config.py`, `app/logging_setup.py` | Paper-only configuration and structured application logs. |
| `app/brokers/alpaca.py` | Read-only transport, SDK calls and validated account, position and clock models. |
| `dashboard/main.py`, `.streamlit/config.toml` | Local dashboard, dual timezone display, manual refresh and loopback binding. |
| `tests/conftest.py`, `tests/test_config.py`, `tests/test_broker.py`, `tests/test_dashboard.py` | Offline enforcement, configuration, logging, SDK response and interface tests. |
| `.github/workflows/tests.yml` | Install dependencies, check compatibility and run tests on Python 3.12 for pushes and pull requests. |
| `app/__init__.py` and `__init__.py` under `app/brokers`, `market_data`, `strategies`, `risk`, `execution`, `ai`, `storage`, `notifications` | Python packages for the requested project boundaries. |
| `backtests/.gitkeep`, `scripts/.gitkeep` | Preserve the empty directories in Git. |
| `README.md`, `AGENTS.md`, `docs/ROADMAP.md`, `PROGRESS.md` | Beginner setup, permanent trading constraints, phase acceptance criteria and this handoff. |

An ignored `.venv/` contains the installed development environment for this checkout.

## Verification

- **36 tests passed** on CPython 3.12.14 with deprecation warnings treated as errors. Coverage includes conflicting endpoint settings, secret-safe errors, timeouts, redirects, malformed balances, optional fields, fractional positions, an early close and a weekend crossing a US daylight-saving change. Streamlit AppTest exercised successful reads, manual refresh, empty positions and disconnected states.
- **Dependency check passed.** Installed versions were alpaca-py 0.45.0, Streamlit 1.68.0, requests 2.34.2, python-dotenv 1.2.4 and pytest 9.2.0. Their published Python requirements include 3.12. The SDK read methods were checked against the official reference. [Trading client](https://alpaca.markets/sdks/python/api_reference/trading/trading-client.html) · [Account](https://alpaca.markets/sdks/python/api_reference/trading/account.html) · [Positions](https://alpaca.markets/sdks/python/api_reference/trading/positions.html) · [Clock](https://alpaca.markets/sdks/python/api_reference/trading/clock.html) · [Streamlit installation](https://docs.streamlit.io/get-started/installation/command-line)
- **Startup check passed.** A temporary local Streamlit process returned HTTP 200 and `ok` at `/_stcore/health`, then stopped.
- **Git ignore checks passed** for local environment files, Streamlit secrets, SQLite journal files and logs. All broker tests used fixtures. GitHub-hosted CI will run when the work is pushed.

## Exact commands for this checkout

The virtual environment is ready. Run these from Terminal:

```sh
cd /Users/minhocho/Github/trading-bot
source .venv/bin/activate
python -m pip check
python -m pytest -q
umask 077
cp -n .env.example .env
chmod 600 .env
nano .env
```

Replace the two placeholders with the selected Alpaca **paper** account's key ID and secret on this machine. Keep `APCA_API_BASE_URL=https://paper-api.alpaca.markets`. In nano, press Ctrl+O, Enter, Ctrl+X. Start the dashboard from the same terminal:

```sh
python -m streamlit run dashboard/main.py
```

Open [the local dashboard](http://127.0.0.1:8501). Stop it with Ctrl+C. For a fresh clone, see the Python 3.12 installation commands in [README.md](README.md).

## Decisions and remaining checks

- This version assumes a USD paper account and one trusted user on the local machine. The repository root serves as the project root. SQLite persistence, strategy interfaces, risk enforcement, approval workflows, AI and deployment are scheduled for their respective phases.
- The display uses the broker's actual balance. To evaluate against the planned $10,000 baseline, create or select a paper account with that starting balance. The program has no account-reset operation. [Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading)
- The three broker reads happen sequentially. A quote or balance can move between them. Reported buying power may include margin. Displayed cash alone does not establish settled funds. The source for settlement-aware purchasing capacity must be verified before Phase 4.
- The HTTP adapter uses the pinned SDK's private session hook to enforce the GET allowlist and timeouts. Keep the transport tests when upgrading the SDK. Extended-session coverage and historical data entitlements remain open for later phases.
- **Next step:** compare the successful dashboard snapshot with the selected paper account on Alpaca. Confirm equity, cash, positions and regular-session status. After that check, approve Phase 2 if you want market data collection and SQLite storage to begin. [Roadmap](docs/ROADMAP.md)

## Resumed December 5, 2026

The owner authorized Phase 2. Phase 1 configuration remediation is saved and its 39 tests pass. Authenticated paper account, positions and clock reads succeeded on December 4. See [the audit](docs/PHASE_1_AUDIT.md).

Phase 2 is in progress. Added `app/storage/db.py` with transactional schema versioning, WAL connections, read-only connections, persistent 19-symbol watchlist, validation, and transactional subscription-capacity enforcement. Added `tests/test_storage.py`. The complete current suite passes 47 tests with zero failures or skips.

Historical bars storage, downloads, collector, sessions, aggregation, quality reporting, dashboard enhancements, export and Phase 2 operational documentation remain pending. The watchlist currently validates ticker syntax. Provider asset eligibility checks remain to be integrated. Phase 2 acceptance has not been reached.
