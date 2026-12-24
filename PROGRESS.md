# Phase 1 progress · 2026-12-03

**Current status (December 24, 2026):** Phase 2 implementation complete. Offline acceptance tests and bounded authenticated checks passed; sustained live-session bar delivery remains unverified. Phase 1 owner visual comparison remains outstanding. Phase 3 is not authorized. See the latest entries below. Earlier entries preserve historical evidence.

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

## Phase 2 resumed December 24, 2026

- Local baseline checkpoint: `bc556e4`. Git exclusions checked for credentials, local environments, databases/journals and logs. No push authorized or performed.
- Baseline regression: 47 tests passed; dependency check passed.
- Implementation sequence: bars/resumable downloads; calendars/sessions; independent collector/recovery; aggregation/quality; eligibility; dashboard/export; acceptance tests and operations guide.
- Official Basic plan documentation reviewed: IEX real-time, 30 streaming symbols, 200 historical calls/minute, historical availability advertised since 2016, recent historical access restrictions. Default IEX; explicit isolated SIP history; conservative 16-minute historical cutoff. No paid feed activation.
- Authenticated Phase 2 access and actual database coverage are not yet verified. No target history range was specified; downloads will be explicit and coverage reported from stored records.

### Milestone 1 — historical storage and downloads

Implemented schema v2, validated minute OHLCV/VWAP/count models, feed/adjustment isolation, deterministic upserts, historical repair precedence, SDK pagination, bounded retries and rate pacing. Daily chunks commit bars and resume cursor atomically; rerunning the same range resumes it, explicit refresh rechecks it. All 59 tests passed. Downloads use half-open UTC ranges and stable ticker identity (`asof=-`). No authenticated download performed at this milestone.

### Milestone 2 — calendars and timezones

Broker calendar caching now stores trading and nontrading dates, regular/extended boundaries and fetch times. SDK exchange-local times are normalized to UTC; displays support New York and Seoul. Unknown calendar coverage and unverified extended/overnight periods remain explicit. Early-close, holiday, weekend and DST tests pass. Regression: 61 tests passed.

### Milestone 3 — independent collection and recovery

Added an independent IEX bar/updated-bar worker, Basic 30-symbol cap, OS process lock, graceful stop, persisted worker status, SDK reconnect/staleness handling, dynamic watchlist reload and day-by-day historical gap repair. Repair cursors persist across restarts and advance only after writes succeed. Recent stream data and historical repair use isolated provenance; historical results take precedence. Regression: 64 tests passed. Live stream access not yet authenticated.

### Milestone 4 — aggregation and quality

Added session-aligned 1/5/15/30-minute, hourly and daily aggregation with volume-weighted VWAP, observed/expected counts and completeness flags. Feed/adjustment mixing is rejected. Quality reports include regular-session missing-minute candidates, unknown calendar dates, zero volume, duplicates and session-aware staleness. No synthetic fills; IEX gaps may reflect no eligible trades. Regression: 66 tests passed.

### Milestone 5 — provider eligibility

Added fresh provider validation of active/tradable US equities on supported exchanges, restricted to the reviewed 19-symbol universe. Missing, stale, unknown, leveraged/inverse and unsupported products fail closed. Collector checks eligibility before subscribing; UI/CLI enable and download actions validate first. This is research eligibility, not execution authorization. Regression: 73 tests passed.

### Milestone 6 — dashboard and export

Added an offline-capable Streamlit market-data page with stored coverage, worker heartbeat, research watchlist management, provider eligibility refresh, explicit resumable historical downloads, quality reports, session/timeframe selection, charts and CSV export including UTC/New York/Seoul times. Added CLI init/download/calendar/collect/quality/coverage/export/watchlist/validation and online backup commands. Regression: 77 tests passed, including SDK HTTP pagination and Streamlit offline/error tests. Authenticated sampling is being checked separately.


### Milestone 7 — Phase 2 implementation acceptance

**Implementation complete; stop at the Phase 2 boundary.** No strategies, orders, AI, paid subscriptions, live trading or deployment were introduced. No GitHub push was performed.

Delivered files:

- `app/market_data/models.py`, `provider.py`, `download.py`: validated minute bars, restricted SDK transport, pagination, paced retries and resumable history.
- `app/storage/db.py`, `market.py`: transactional schema v1-to-v2 migration, feed/adjustment-aware bars, download jobs, calendar cache, eligibility, collector cursors and status.
- `app/market_data/sessions.py`, `collector.py`, `analysis.py`, `eligibility.py`: exchange calendars and dual timezone handling, independent IEX collection/recovery, session aggregation/quality and provider research eligibility.
- `app/market_data/cli.py`: operations CLI including online backup and CSV export.
- `dashboard/market_data.py`, `dashboard/pages/1_Market_Data.py`: separate Streamlit market-data management page; account behavior preserved.
- Six new test modules plus migration/capacity tests in `tests/test_storage.py`; workflow renamed for paper/market data. `scripts/verify_stream.py` provides a bounded authenticated handshake probe.
- Updated README, roadmap, dependency declarations and `docs/PHASE_2_OPERATIONS.md` with beginner commands and recovery guidance.

#### Offline verification

- **84 tests passed**, with deprecation warnings treated as errors. The baseline 47 tests remain covered; all network access is blocked in tests.
- Dependency check: no broken requirements. Python compilation and `git diff --check` passed.
- SDK HTTP pagination exercised with explicit feed/adjustment/as-of policy, inclusive-provider/exclusive-local boundaries and paper endpoint rejection.
- Tests cover resume/cancellation/rollback, correction precedence, isolation, migration, process locks, persisted repair cursors, reconnect backoff, invalid stream callbacks, holiday/early-close/DST sessions, aggregation completeness, quality gaps, eligibility expiry and dashboard offline/populated/error states.
- CSV export produced 42 five-minute regular-session bars from the early-close IEX sample. SQLite online backup succeeded.
- Credential-value scan passed across 51 source/documentation files without printing values. Git exclusions rechecked for keys, environment files, database journals/locks, exports, backups and Streamlit secrets.
- GitHub-hosted CI remains **not run**; local changes must not be pushed without owner approval.

#### Authenticated API verification — separate from implementation

Local paper credentials were used for restricted reads only. The sandbox initially could not connect; approved network access allowed verification.

- All **19** reviewed symbols passed current provider asset validation.
- Paper calendar reads succeeded, including the November 27 early close and surrounding closed date.
- IEX raw and SIP raw historical requests succeeded, independently persisted. This confirms access to those sampled historical requests; it does not promise all feeds/ranges.
- A 20-second IEX WebSocket probe confirmed **authenticated=true**, **subscribed=true**, **bars_received=0**. It ran outside the supported trading session. Authentication/subscription is verified; actual live-session bar delivery and real disconnect/reconnect observation remain unverified. Reconnect behavior has offline test coverage.
- A bounded 45-second independent collector run repaired all 19 symbols, saved 19 cursors through `2026-12-24T03:05:00Z`, and exited with persisted status **stopped**. No collector was left running.

#### Actual historical coverage — not a full backfill

At final inspection, the local ignored database contained **7,528 one-minute bars across 20 symbol/feed datasets**, all raw:

| Sample | Stored bars | Actual timestamp span (UTC) |
| --- | ---: | --- |
| SPY IEX, November 27 | 220 | 2026-11-27 13:00–18:19 |
| SPY SIP, November 27 | 762 | 2026-11-27 09:00–21:59 |
| Recent IEX, all 19 symbols | 6,546 | 2026-12-23 13:07–21:56 (combined span) |

The November 27 IEX sample contains all **210 expected regular-session minutes**, with no missing regular minutes, duplicates or zero-volume bars. Recent IEX coverage is sparse for some symbols: candidate missing regular minutes range from 0 to 300 of 390. These can reflect IEX's single-exchange activity and require investigation before research; no prices were filled. Counts and first/last timestamps do not establish continuous coverage. No years-long history, adjusted datasets or overnight data were downloaded.

#### Assumptions, limitations and next steps

- No target history range was specified. Explicit CLI/dashboard ranges control downloads; the collector initially repairs approximately one day. A full backfill is an operational choice, not silently assumed completed.
- Conservative Basic policy: IEX stream only, 30-symbol cap, 16-minute historical cutoff, separate SIP history, no feed substitution. SDK pagination retries and transport hooks remain covered by tests before upgrades.
- Research eligibility is limited to the reviewed universe and fresh provider metadata. Future execution still needs independent settled-cash, instrument and risk checks.
- Overnight/feed eligibility remains unverified; unknown session coverage stays explicit. No future exchange-expansion dates are hardcoded.
- Live-session bar delivery, a sustained collection soak and owner dashboard comparison remain operational verification items. Run the documented collector during an open session and inspect quality/heartbeat before relying on the data for research.
- Phase 3 requires separate approval. No Phase 3 work has begun.
