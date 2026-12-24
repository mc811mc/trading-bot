# Phase 2 operations

This phase collects and manages research data. It cannot submit orders. The paper-account dashboard keeps its original three-read allowlist; the separate data provider permits only historical bars, paper assets and paper calendar GETs. Market data uses Alpaca's data host with the same locally supplied paper credentials. That host is not a live trading endpoint.

## What the data means

The default is **IEX / raw / one-minute bars**. IEX covers one exchange, not the whole US market. Explicit SIP historical downloads are separate datasets. Each key includes symbol, feed, adjustment and UTC timestamp; feed and adjustment types never merge. No paid subscriptions are activated. Overnight feeds are not enabled. The 19 reviewed symbols are SPY, QQQ, IWM, DIA, AAPL, MSFT, NVDA, AMD, AVGO, AMZN, META, GOOGL, TSLA, XLK, XLF, XLE, SMH, TLT and GLD.

Current official Basic documentation lists free IEX real-time data, 30 streaming symbols, 200 historical requests/minute, history advertised since 2016 and recent historical restrictions. These are provider capabilities, not proof that this account or database has all of that data. The application conservatively ends historical requests at least **16 minutes before now**, including IEX requests. The HTTP transport spaces calls by at least 0.5 seconds per provider instance (including SDK pagination); concurrent applications may share an account limit and receive bounded 429 retries. It honors numeric Retry-After up to 60 seconds and retries network errors/429/selected 5xx responses up to four attempts. Other statuses, including redirects and access denial, stop the operation.

Sources checked December 24, 2026:

- [Basic entitlements](https://docs.alpaca.markets/us/docs/about-market-data-api)
- [Historical bars: pagination, adjustments, feeds and timestamp boundaries](https://docs.alpaca.markets/us/reference/stockbars)
- [Historical SDK](https://alpaca.markets/sdks/python/api_reference/data/stock/historical.html)
- [Streaming SDK](https://alpaca.markets/sdks/python/api_reference/data/stock/live.html) and [stream feeds and updated bars](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data)
- [Calendar SDK](https://alpaca.markets/sdks/python/api_reference/trading/calendar.html) and [calendar fields](https://alpaca.markets/sdks/python/api_reference/trading/models.html#alpaca.trading.models.Calendar)
- [Asset SDK](https://alpaca.markets/sdks/python/api_reference/trading/assets.html)

The pinned alpaca-py 0.45.0 implementation was inspected and exercised with mocked HTTP pagination. The SDK session hook is still private: transport tests are required before SDK upgrades. Stream reconnection uses this pinned SDK's public `run`, `stop`, subscription and data-timeout options.

## First run

From the repository root, activate the existing environment, or follow README's fresh-install steps. Credentials remain in your private `.env`; never paste them into chat or command arguments.

```sh
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m pip check
python -m pytest -q
python -m app.market_data.cli init
python -m app.market_data.cli validate-assets
```

The database defaults to `data/market.sqlite3`, which Git ignores. All CLI commands accept `--db PATH` **before** the subcommand. The Streamlit page uses this default, or `QUANTBOT_DATA_DB` from the shell. Run from the repository root so `.env` resolves consistently.

Provider validation requires an active, tradable US equity on a supported exchange and membership in the reviewed universe. Unknown instruments and suspected leveraged/inverse products fail closed. Cached eligibility expires after 24 hours. This check permits research monitoring only; it is not a substitute for future instrument and settled-cash checks at execution time.

## Historical downloads and resumption

Choose explicit UTC timestamps. `start` is inclusive and `end` exclusive. This example checks the early-close day November 27, 2026:

```sh
python -m app.market_data.cli download --symbol SPY --start 2026-11-27T00:00:00Z --end 2026-11-28T00:00:00Z
python -m app.market_data.cli coverage
python -m app.market_data.cli quality --symbol SPY --start 2026-11-27T00:00:00Z --end 2026-11-28T00:00:00Z
```

Rerun the identical command after failure. Each day-sized chunk and cursor commit together; a failed chunk is retried. The SDK exhausts pagination within a chunk. Empty responses also advance the request cursor, so **job complete means the range was checked, not that every expected minute exists**. Partial jobs retain their last successful cursor. Use `--refresh` to redownload a completed range, including after corporate actions or provider corrections. Adjustment results can change over time; this phase is not a point-in-time corporate-action archive. Historical requests use `asof=-` to avoid silently combining renamed symbols; pre-rename history may require a separately reviewed ticker in a later scope.

Use `--feed sip` for separate delayed consolidated history and `--adjustment split`, `dividend` or `all` for separate adjusted data. An entitlement denial stops the request; no feed substitution or purchase occurs. No years-long download target is assumed. Coverage lists actual record counts and first/last timestamps per dataset, not uninterrupted coverage.

## Independent collector

In a separate Terminal:

```sh
cd /Users/minhocho/Github/trading-bot
source .venv/bin/activate
python -m app.market_data.cli collect
```

For a bounded operational check, use `python -m app.market_data.cli collect --duration 45`. To verify IEX authentication/subscription without storing bars, run `python scripts/verify_stream.py`; it stops after 20 seconds and reports only acknowledgement booleans and a count. No bar during a closed session is not evidence of an authentication failure.

Keep that terminal running. The collector does not depend on Streamlit. It subscribes to IEX minute bars and updated bars for enabled, validated symbols. One local collector may run per database. The OS releases its lock on a crash. Avoid running collectors against multiple databases on the same account: provider connection limits still apply.

The pinned SDK reconnects with backoff and resubscribes after socket failures; its data timeout is 90 seconds. The outer worker restarts a terminated stream on subsequent cycles. Subscription/authentication failure never enables a different feed. It refreshes the calendar and assets daily, checks watchlist changes each cycle, and records heartbeat/state. Network repair failures back off from 5 to 60 seconds. Invalid bars/storage failures stop collection rather than silently dropping data. Check the worker's terminal and `coverage` output after failure.

Historical repair starts with about one day on first launch. It advances a persisted cursor for each symbol, retries missed chunks after restart and overlaps the prior five minutes for corrections. It ends 16 minutes behind current time; recent stream gaps are therefore provisional until repair catches up. Historical values take precedence over delayed stream updates. Longer historical coverage requires an explicit download. Closing the dashboard does not stop the collector. Press Ctrl+C to request a graceful stop; allow an in-flight bounded request/chunk to finish. No service auto-start or cloud deployment is installed.

```sh
python -m app.market_data.cli watchlist
python -m app.market_data.cli watchlist --symbol TSLA --disable
python -m app.market_data.cli watchlist --symbol TSLA
```

Enabling revalidates provider eligibility. The next collector cycle reloads the list. Basic capacity is capped at 30; the reviewed universe currently has 19 symbols.

## Sessions, quality and CSV

Calendar requests cache trading dates and nontrading dates. Naive SDK calendar times are explicitly interpreted in America/New_York and converted to UTC. DST and early closes come from the broker calendar, not a hardcoded holiday table. Pre-market and after-hours classification requires the corresponding provider boundaries. Missing calendar coverage is `unknown`; other extended periods are `unverified_extended`. Overnight availability and future 23/5 changes are not inferred. This calendar classifies research bars; it does not establish an instrument's execution eligibility.

Aggregation supports 1/5/15/30-minute, hourly and daily intervals, anchored to each selected session's open and clipped at its close. It never crosses session/day boundaries. OHLC, volume, count and volume-weighted VWAP use existing bars only. `complete` compares observed minutes to the expected interval. A short final early-close bucket can be complete. Missing minutes are not forward-filled. IEX may legitimately omit a minute with no qualifying trades, so missing-minute counts are candidates for investigation, not proof of collector loss.

Quality reports show missing regular-session minutes, unknown calendar days, zero volume, duplicate timestamps, last bar and staleness. Staleness is flagged only for current regular-session monitoring with a 20-minute tolerance; old historical queries are not labelled stale just because they are old. Missing calendars prevent meaningful gap coverage and aggregation. Database primary keys prevent duplicate stored minutes.

```sh
python -m app.market_data.cli export --symbol SPY --start 2026-11-27T00:00:00Z --end 2026-11-28T00:00:00Z --timeframe 5Min
```

CSV files are written under ignored `data/exports/` with unique filenames and include dataset identity, session, completeness and UTC boundaries. Use `--session pre_market` or `after_hours` for those sessions. The Streamlit **Market Data** page offers the same inspection and browser CSV download, with both New York and Seoul times. Dashboard downloads are limited to 31 days per action; use the resumable CLI for larger ranges. The page does not start a background collector.

## Backup and recovery

```sh
python -m app.market_data.cli backup
```

This uses SQLite's online backup API, including committed WAL content, and writes an ignored timestamped file under `data/backups/`. Do not copy only the main SQLite file while writers are active. To restore, stop the collector and dashboard, retain the existing database and its journals as a recovery copy, then use a backup as the database path. For example, pass `--db data/backups/NAME.sqlite3` to the CLI and set `QUANTBOT_DATA_DB` to that same path for Streamlit. Verify `coverage` before restarting collection. Database migrations are transactional and reject unknown newer schema versions.

## Acceptance evidence

Automated tests are offline and block sockets. They cover paper-endpoint rejection, GET-only allowlists, redirects, SDK pagination, feed separation, resumption, duplicates/corrections, invalid bars, locks/cursors, calendar boundaries/DST, aggregation/quality, provider eligibility, CLI and Streamlit behavior. GitHub Actions remains unverified until an approved push occurs. See PROGRESS.md for exact final test counts and separately reported authenticated access and actual stored coverage. No Phase 3 strategy or backtest implementation is included.
