# Instructions for work on this repository

## Scope and approval

- Work on the phase the owner has approved. Stop at each phase boundary and record delivered files, verification, assumptions, open items and next steps in `PROGRESS.md`. Keep the implementation plan and setup instructions understandable to a beginner.
- Phase 1 allows read-only Alpaca paper account, positions and clock requests, a local dashboard, tests and CI. Order submission, live trading, strategy implementations and AI integration belong to later phases.
- Use Alpaca paper accounts throughout development. Fail closed before connecting if a live or unrecognized trading endpoint is configured. Live deployment requires separate, explicit owner authorization in Phase 9. Charles Schwab is reserved for discretionary use by the owner.
- The owner is based in South Korea, focuses on intraday and swing trading, and describes their risk tolerance as moderate. The paper evaluation baseline is USD 10,000. The prospective USD 5,000–25,000 capital range is planning context. Read balances from the broker.

Phase 2 is authorized for market data infrastructure, SQLite storage, historical downloads, independent collection and dashboard data management. Phase 3 requires separate approval. The expanded research universe adds XLK, XLF, XLE, SMH, TLT and GLD. Use Basic free-plan entitlements and keep feeds and adjustment types isolated.

## Engineering and credentials

- Use Python 3.12, alpaca-py, Streamlit and pytest with GitHub Actions. Use pandas and NumPy for analysis, SQLite for persistence, QuantConnect LEAN for future backtesting, OpenAI for future analysis, Telegram for future notifications and AWS Lightsail for eventual deployment. Introduce dependencies only when the current phase needs them. Explain significant substitutions. Avoid unnecessary paid services.
- Verify broker capabilities and SDK compatibility against current official documentation before implementing or changing an integration. Use supported APIs. Keep broker reads, market data, strategy proposals, deterministic risk decisions, execution, storage and UI in separate modules as they are introduced.
- Receive keys through environment variables. A private local `.env` may supply these variables. Keep only placeholders in `.env.example`. Never request credentials in chat, print or log keys, expose raw authenticated requests, or commit secrets, local environment files, databases or sensitive logs.
- Use structured, sanitized operational logs. Automated tests must mock broker connections. CI needs no broker credentials. Tests and CI must never submit orders, including paper orders.

## Mandate and risk decisions

- Trade long-only US stocks and non-leveraged ETFs using settled cash. Prohibit borrowing, leverage, short sales, options, futures, forex and crypto. Validate instrument eligibility for each proposed trade.
- Separate signal generation from authorization. Future strategies and AI may propose trades with rationale. All proposals, including manually revised orders, must pass deterministic risk and execution checks before submission.
- **Supervised mode** supports analysis, recommendations and manual approval, modification or rejection. **Autonomous mode** runs validated rule-based strategies independently of Streamlit. **Protective mode** blocks new positions, manages existing exposure under predefined rules, and suspends trading on critical errors or abnormal conditions. Provide an emergency kill switch. Default to protective or read-only whenever state is uncertain.
- Future execution must validate settled cash and broker buying power, size each position, enforce the cash reserve, prevent duplicate orders, reject stale data and validate the market session. Reconcile broker orders and positions, handle partial fills and connectivity failures, and persist risk state and suspensions across restarts. Suspend when reconciliation or settlement data is insufficient.
- Treat the following limits as provisional, configurable Phase 4 controls. Stop orders, position sizing and software limits cannot guarantee maximum realized losses.

| Control | Initial setting |
| --- | --- |
| Maximum planned risk per trade | 0.25% of account equity |
| Daily loss threshold | 1% |
| Weekly loss threshold | 2.5% |
| Drawdown requiring suspension and review | 5% |
| Maximum allocation per position | 10% of account equity |
| Maximum simultaneous automated positions | 3 |
| Minimum cash reserve | 20% |

## Research and sessions

- Initial research universe is SPY, QQQ, IWM, DIA, AAPL, MSFT, NVDA, AMD, AVGO, AMZN, META, GOOGL and TSLA. Research inclusion alone grants no execution approval.
- Design the future strategy interface to support opening range breakout, VWAP mean reversion, intraday momentum, EMA trend-following swing trading, and AI-assisted news and catalyst analysis. Assume no profitability. Require historical backtests with realistic transaction costs, out-of-sample validation and forward paper testing before deployment.
- Use timezone-aware UTC timestamps internally. Display both `Asia/Seoul` and `America/New_York` using their timezone rules. Obtain sessions from a reliable broker or exchange clock/calendar covering daylight saving changes, weekends, holidays and early closes.
- Design for regular, pre-market, after-hours and overnight sessions as availability evolves toward 23/5. Never hardcode exchange expansion dates. Initially limit autonomous trading to the regular session. Future supervised extended-hours execution requires eligible limit orders, confirmed instrument and session eligibility, and all ordinary risk checks.
