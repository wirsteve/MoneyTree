# Requirements Specification

| Field | Value |
|---|---|
| Status | Draft v0.1 — awaiting owner review |
| Date | 2026-12-03 |
| Traceability | Each requirement ID maps to tests/evidence in `VALIDATION_PLAN.md` §10 |

Keywords **MUST**, **MUST NOT**, **SHOULD**, **MAY** follow RFC 2119. Requirement ID prefixes:

| Prefix | Area |
|---|---|
| GR | Non-negotiable financial guardrails (deterministic, AI-independent) |
| SR | Security and separation of AI from production |
| BR | Brokerage integration |
| DR | Market data |
| FR | Functional (research → execution → reporting) |
| CI | Continuous improvement and change control |
| OX | Owner experience |
| NFR | Non-functional |
| CG | Compounding-first capital growth (ADR-015) |

---

## 1. Context

One owner, one dedicated, manually funded **cash** brokerage account. **Starting capital USD 150, no further deposits** (ADR-015). Instruments: fractional shares of liquid US ETFs at the current capital; US-listed options on liquid underlyings when a capital tier unlocks them (`docs/STRATEGY_SELECTION.md` §4). Trading horizon: days to weeks (no high-frequency or latency-sensitive trading). The production decision path is deterministic code. AI is used for research, development, validation support and reporting.

## 2. Definitions

- **Opening order**: an order that increases risk (opens or adds to a position).
- **Closing order**: an order that strictly reduces or eliminates an existing position's risk.
- **Max loss (worst-case loss)**: the largest possible loss of a position, including all premiums, fees and any obligation arising from exercise or assignment, computed at order entry from the order's legs alone.
- **Defined-risk structure**: a position whose max loss is finite and fully known at order entry, *and* that is fully collateralised in cash.
- **Approved strategy version**: an immutable strategy spec plus code version whose validation evidence the owner has explicitly approved (`CI-04`).
- **Halt**: no new opening orders; closing orders for risk reduction are still permitted unless the owner selects *freeze*.
- **Freeze**: no orders of any kind.

## 3. Non-negotiable financial guardrails (GR)

All GR requirements **MUST** be enforced by the independent risk gate (`riskgate` package, separate process), **and** additionally checked by the strategy and execution layers (defense in depth). The risk gate **MUST NOT** depend on any AI model at runtime. Failure of any check rejects the order (fail closed).

### Account and money movement
- **GR-01 Single account.** The platform MUST operate on exactly one broker account, identified by an account ID in the owner-approved limits file. Any order, position or balance reference to another account MUST cause a halt and an alert.
- **GR-02 No money movement.** The platform MUST contain no code path that initiates deposits, withdrawals, transfers, ACH/wire, journal or sweep instructions. Broker credentials SHOULD be scoped to exclude these capabilities where the broker supports scoping. A static test MUST fail the build if any money-movement endpoint is referenced.
- **GR-03 No margin, no borrowing.** In **cash mode** (default) the platform MUST verify at startup, at every reconciliation and at least daily that the account is a cash account; if the broker reports margin enabled, the platform MUST halt. **Defined-risk mode** (only if the owner approves ADR-003 Option B) permits a margin-*approved* account used without borrowing: every position fully cash-collateralised, any margin debit balance, negative cash, margin call or borrowing flag MUST halt immediately, and only European cash-settled index options (no early assignment or share delivery) are permitted for multi-leg structures.
- **GR-04 Settled funds only.** An opening order MUST be rejected unless its max cash requirement ≤ settled cash − cash reserved for working orders − cash reserved as collateral − owner-configured cash buffer.
- **GR-05 Settlement and trading-pattern rules.** The platform MUST keep its own settled-cash ledger (T+1 for options and equities, broker holiday calendar), reconcile it with the broker before every opening order, and prevent good-faith violations, free-riding and liquidation violations (a cash account restricted for 90 days would halt the strategy). Purchases MUST be funded only from settled cash, never from unsettled sale proceeds or instant-deposit credit; a roll is two orders and the new leg is funded only from already-settled cash. Any broker restriction or freeze flag MUST halt. FINRA's pattern-day-trader rule was replaced on 2026-06-04 and never applied to cash accounts; day trades are counted for telemetry, and the broker's current house rules apply. Default policy: no same-day open-and-close round trips except risk-reducing exits.

### Position structure and obligations
- **GR-06 Defined risk only.** Only whitelisted structures are permitted. **Cash mode:** long calls, long puts, and cash-secured puts with full strike × multiplier settled cash reserved (covered calls only if a later ADR permits holding shares). **Defined-risk mode (owner-approved only):** additionally debit/credit vertical spreads and iron condors on European cash-settled index options, with width × multiplier cash reserved. Naked short options, short stock, ratio spreads with uncovered legs and any structure without finite max loss MUST be rejected in every mode. Each additional structure requires a decision record and owner approval.
- **GR-07 No unintended exercise or assignment.** The platform MUST close (or let expire only if provably worthless by the configured margin) all option positions before the configured cut-off ahead of expiration (default: close by 15:00 ET on the last trading day before expiration day; configurable but never later than 14:30 ET on expiration day — brokers may force-close in the last 30 minutes and after-hours moves can change moneyness until the 17:30 ET exercise deadline). Unexpected assignment or exercise detected at reconciliation MUST be handled as a defined state (halt opening, alert, close resulting stock position next session with limit orders). Short calls MUST be closed before an ex-dividend date where early assignment is economically rational (extrinsic value < dividend). Short legs that become in-the-money beyond a configured threshold MUST trigger an exit. The platform MUST NOT submit exercise instructions.
- **GR-08 No additional obligations.** The platform MUST reject any order whose worst case could create an obligation exceeding cash reserved for it (e.g. assignment on a short put without full collateral, exercise of a long ITM option without cash to take delivery).
- **GR-09 Spreads as single orders.** Multi-leg structures MUST be submitted as a single multi-leg order where the broker supports it. Legging into a spread (submitting a short leg before its protecting long leg is filled) MUST NOT occur. If the broker lacks multi-leg orders, that structure is disabled.

### Limits (owner-configurable values, hard-coded ceilings)
- **GR-10 Configurable limits.** The risk gate MUST enforce at least: max loss per position (% of equity and absolute), max aggregate open max-loss, max per-underlying exposure, max open positions, max contracts per order, max orders per day, daily loss limit (halts opening for the day), weekly loss limit, max drawdown from high-water mark (hard halt requiring owner re-enable), minimum cash buffer, and liquidity minimums (open interest, volume, bid-ask spread as % of mid).
- **GR-11 Hard ceilings.** The code MUST contain absolute ceilings that configuration cannot exceed (e.g. per-position max loss ≤ 5% of equity, aggregate open max-loss ≤ 50% of equity). Raising a ceiling requires a code change, independent review and owner approval.
- **GR-12 Order type controls.** Options orders MUST be limit orders with DAY time-in-force during regular hours only. The limit price MUST lie within a configured band of the current mid, and never beyond the natural price. Market orders and extended-hours options orders MUST be rejected.

### Order integrity
- **GR-13 No duplicates.** Each order intent MUST carry a deterministic idempotency key derived from (strategy version, signal time, instrument, side). At most one working order per (strategy, underlying) at a time. Before any submission the platform MUST reconcile working orders and positions with the broker. A submission whose outcome is unknown (timeout) MUST be resolved by querying the broker before any retry.
- **GR-14 Rate limits.** The platform MUST cap order submissions per minute and per day, below the broker's own limits.
- **GR-15 Reject unreliable data.** Orders MUST be rejected when any input is stale (age > configured max, default 10 s for quotes used in order pricing), incomplete (missing legs, missing Greeks where required), inconsistent (bid > ask, crossed or zero-width markets, negative prices, IV outside sane bounds) or outside regular market hours per the exchange calendar.

### Shutdown and integrity
- **GR-16 Emergency shutdown.** At least three independent kill paths MUST exist: (a) command-center button, (b) a reply/action from a notification channel or a single authenticated HTTPS call, (c) a broker-side action the owner can take without the platform (revoke the platform's access in the broker app). Paths (a) and (b) MUST stop new orders within 10 seconds and offer *halt*, *halt + cancel working orders*, and *flatten* (close all positions with protective limit orders). Kill state MUST be persisted and survive restarts; re-enabling requires explicit owner action.
- **GR-17 Integrity suspension.** The platform MUST halt automatically when it cannot establish integrity, including: position or cash reconciliation mismatch, unknown order state, limits-file checksum mismatch, clock drift > 1 s, missing heartbeat from any production component, repeated broker errors, data-feed outage, unhandled exception in the order path, or the kill-switch state store being unreachable (fail closed).
- **GR-18 Loss not bounded by funding.** Risk calculations MUST NOT assume the account balance caps loss; every position's max loss is computed from its legs.

## 4. Security and AI separation (SR)

- **SR-01** Production brokerage credentials MUST exist only in the production secrets store of the production host. They MUST NOT be present in this repository, CI, development containers, Claude Code sessions, or any AI agent's context.
- **SR-02** No AI model, agent, MCP server or skill MAY hold credentials that can place orders, alter limits or disable safeguards in production.
- **SR-03** The production limits file MUST be owner-approved: the risk gate loads it only if its SHA-256 matches the hash the owner approved through an authenticated owner action. AI agents MUST NOT be able to perform that approval.
- **SR-04** The risk gate MAY tighten limits automatically (e.g. after drawdowns) but MUST NOT loosen them without owner approval.
- **SR-05** All third-party code (libraries, skills, MCP servers) MUST be reviewed, version-pinned and recorded in `SKILLS_INVENTORY.md` before use. Lockfiles MUST be committed; CI MUST run dependency vulnerability audits.
- **SR-06** The command center MUST require strong authentication (passkey/WebAuthn or equivalent plus device binding) and MUST be served only over TLS.
- **SR-07** The production host MUST follow least privilege: separate OS users/containers for risk gate, executor and dashboard; outbound network allowlist limited to broker, data vendors and notification service.
- **SR-08** Every security-relevant action (login, kill switch, limit approval, strategy approval) MUST be written to the append-only audit log.

## 5. Brokerage integration (BR)

- **BR-01** Use only the broker's official, documented interfaces and comply with its agreements. No unofficial or reverse-engineered APIs, scraping or circumvention of broker controls.
- **BR-02** The integration MUST allow a deterministic program (not an LLM) to submit orders, so the independent risk gate sits in the only order path.
- **BR-03** The integration MUST support unattended operation for the token lifetime with a documented, owner-performed re-authorisation procedure; expiring credentials MUST be alerted ahead of expiry and MUST NOT halt in an unsafe state.
- **BR-04** The integration MUST provide: balances incl. settled cash, positions, working orders, order status, fills, order cancel, multi-leg limit orders for the permitted structures, and option chains or a documented alternative source.
- **BR-05** All broker interaction MUST go through one adapter interface so the broker can be swapped; a simulated broker implementing the same interface MUST exist for testing.
- **BR-06** The adapter MUST record every request and response (secrets redacted) in the audit log.

## 6. Market data (DR)

- **DR-01** Live quotes for underlyings and option chains (bid, ask, last, volume, open interest) with timestamps; Greeks/IV either from the provider or computed by `moneytree.analytics`.
- **DR-02** Historical options data (end-of-day at minimum; intraday preferred) with bid/ask, covering multiple market regimes including 2018, 2020 and 2022 stress periods.
- **DR-03** Corporate actions, dividends/ex-dividend dates, earnings dates and the exchange calendar (holidays, early closes).
- **DR-04** Each datum MUST carry source and as-of timestamp; data quality checks MUST run on ingest and quarantine failing records.
- **DR-05** Backtests MUST be point-in-time: no look-ahead, no survivorship bias where the data allows.

## 7. Functional requirements (FR)

### Research and opportunity identification
- **FR-01** Screen an owner-configurable universe of liquid optionable underlyings (default: broad ETFs and mega-cap equities meeting liquidity minimums) and produce daily opportunity candidates per approved strategy.
- **FR-02** Compute option analytics: theoretical prices (European and American), Greeks, implied volatility, IV rank/percentile, term structure, skew, realised vs implied volatility.
- **FR-03** Classify the market regime (e.g. trend, volatility level and direction, event risk) with documented, testable features. Each strategy declares the regimes it is validated for; outside those it does not open positions.

### Strategy development and validation
- **FR-04** Strategies are defined by a versioned, declarative spec (entry, sizing, exit, structure, universe, regime filters, parameters) plus deterministic code; the spec is the single source of truth for both backtest and production.
- **FR-05** The backtester MUST model bid/ask fills (configurable fill model, default mid + 50% of half-spread adverse), commissions and regulatory fees, early assignment risk, expiration, dividends and the same guardrails as production.
- **FR-06** Validation MUST be performed by a component and process independent of the strategy author, against the gates in `VALIDATION_PLAN.md` §6.
- **FR-07** Strategies are compared on net-of-cost, ruin-constrained compounded growth (CG-01) with confidence intervals, not on win rate or raw profit. Risk-adjusted metrics (Sharpe, Sortino, Calmar) are reported alongside.

### Execution and position management
- **FR-08** Only approved strategy versions may generate order intents in production.
- **FR-09** Order intents flow strategy → risk gate → executor → broker; the executor rejects intents lacking a valid risk-gate approval token bound to that intent's hash and a short expiry.
- **FR-10** Execution SHOULD work orders with patient limit pricing (start near mid, step toward natural within the band, cancel after timeout) and record slippage vs mid at decision time.
- **FR-11** Position management MUST apply each strategy's exit rules (profit target, stop, time stop, DTE cut-off) and the GR-07 expiration rules; these run even when the strategy is suspended.
- **FR-12** The platform MUST reconcile positions, orders and cash with the broker at least every 5 minutes during market hours and at start and end of day.

### Performance, degradation and suspension
- **FR-13** Compute daily and cumulative P&L (realised, unrealised), fees, slippage, exposure, Greeks, drawdown, Sharpe/Sortino/Calmar with confidence intervals, per strategy and overall, and compare live results to the strategy's validated expectation bands.
- **FR-14** Automatically suspend a strategy (no new entries; existing positions managed to exit) when it breaches its suspension criteria (`VALIDATION_PLAN.md` §9). Re-activation requires owner approval.
- **FR-15** Track execution quality: fill rate, slippage vs modeled, time to fill, rejections.

## 8. Continuous improvement and change control (CI)

- **CI-01** Research agents MAY propose new strategies, parameter changes or retirements, with backtest evidence; proposals MUST NOT modify production code, configuration or approved strategy versions.
- **CI-02** Every proposal MUST pass independent validation before reaching the owner.
- **CI-03** All code, specs and limits are version-controlled; every production release is tagged; rollback to the previous release MUST be a single documented operation.
- **CI-04** Owner approval of a strategy version or limits change is recorded with the exact content hash, validation evidence reference and date.
- **CI-05** Changes to the risk gate, guardrail ceilings or broker adapter require independent review (Codex or human) in addition to tests.

## 9. Owner experience (OX)

- **OX-01** Mobile-first command center showing: starting capital, current account value, settled cash, daily and cumulative P&L, open positions with max loss, trading history, active/suspended strategies and their performance, risk exposure vs limits, system health and outstanding exceptions.
- **OX-02** Kill switch reachable within two taps from the home screen (GR-16).
- **OX-03** Daily executive summary after market close: P&L, positions, actions taken, exceptions, strategy status, and "no trades today, because…" when applicable. Fits on one phone screen with drill-down.
- **OX-04** Immediate notifications for material events: halt/kill, guardrail breach attempt, reconciliation mismatch, strategy suspension, daily loss limit hit, credential expiry ahead, component down, fills (configurable).
- **OX-05** Approval inbox for strategy versions and limits changes showing evidence summary and a clear approve/reject action.
- **OX-06** Operates without the owner's computer or an open Claude Code session.

## 10. Non-functional requirements (NFR)

- **NFR-01 Availability.** Production components available ≥ 99.5% of regular market hours; on failure the system fails closed and alerts within 2 minutes.
- **NFR-02 Latency.** Signal-to-order within 60 s is sufficient; no latency-sensitive strategies.
- **NFR-03 Auditability.** Append-only event log of every signal, intent, risk decision (with reasons), order, fill, reconciliation and owner action, retained ≥ 7 years and exportable for taxes.
- **NFR-04 Reproducibility.** Any backtest or validation run is reproducible from its evidence manifest (code SHA, data hash, config hash, lockfile, seed).
- **NFR-05 Correctness.** Pricing/Greeks/IV cross-validated against a reference library within stated tolerances; risk gate has 100% branch coverage and property-based tests.
- **NFR-06 Time.** All timestamps UTC internally; exchange logic uses the official exchange calendar in America/New_York.
- **NFR-07 Cost.** Recurring infrastructure + data cost target ≤ USD 100/month at launch, reported in the daily summary; owner approves increases.
- **NFR-08 Maintainability.** Typed Python (mypy strict), linted, documented; architecture contracts enforced in CI.
- **NFR-09 Reviewability.** Repository is self-describing for independent review (`CODEX_REVIEW_GUIDE.md`).

## 11. Compounding-first capital growth (CG) — ADR-015

The platform's objective is sustainable compounded growth of the account, not profit per trade. These
requirements apply to research, validation, selection, sizing and reporting.

- **CG-01 Objective function.** Strategies and their sizes MUST be ranked by expected log growth of the
  **account** (equivalently, median compounded wealth over a stated horizon), net of all costs, subject to
  CG-05. No per-trade profit target (for example 2%) is mandated; targets, stops and holding periods are
  research outputs.
- **CG-02 Account vs position returns.** Every report MUST state position-level returns and account-level
  returns separately: account return = fraction of equity in the position × position return.
- **CG-03 Realistic costs and mechanics.** Every backtest and projection MUST model bid-ask spread and
  slippage on entry and exit (default ≥ 5 bps per side for top ETFs, calibrated against live quotes),
  regulatory fees where material, buys funded only from settled cash (T+1; GR-05), the broker's minimum
  order (USD 1 for dollar-based orders), fractional-share availability, and fills no earlier than the
  first price observable after the signal.
- **CG-04 Win rate is not edge.** A win rate MUST be reported with its Wilson 95% interval and next to
  the break-even win rate p* = (average loss + cost) / (average win + average loss). An edge claim requires
  the interval's lower bound to exceed p*, plus the validation gates.
- **CG-05 Ruin-constrained sizing.** The fraction of equity per position MUST be the largest value for
  which the resampled probability of equity ever reaching the drawdown halt (default: 80% of starting
  capital) within three years is ≤ 5% (gate G16), and the 95th-percentile drawdown ≤ 50% of the halt
  distance (G8). Sizing MUST NOT exceed the hard ceilings (GR-11) and MUST NOT use leverage.
- **CG-06 Frequency and holding period.** Trade frequency MUST be bounded by signal frequency and by
  settlement (one position recycles at most every holding period + 1 day). Research MUST report trades
  per year, average holding days, time invested and annual cost drag.
- **CG-07 Probability of exhausting the account.** Projections MUST include P(halt), P(equity ≤ 50% of
  start) and the 5th/50th/95th percentile outcomes over the horizon, not only expected returns.
- **CG-08 Capital-aware strategy set.** Strategies MUST be executable at the current equity without new
  deposits. Strategies needing more capital are recorded with the equity at which they become feasible
  (capital tiers) and are re-evaluated automatically when equity crosses a tier. Moving up a tier still
  needs validation and owner approval.
- **CG-09 Opportunity discovery.** The research plane SHOULD scan a broad, liquidity-filtered universe
  with pre-registered, deterministic signal families and report candidates with their measured
  conditional expectancy. Discovery proposes candidates; only validated, owner-approved strategy versions
  trade (CI-01, FR-08).
- **CG-10 Reinvestment.** Realised gains are reinvested by sizing each new position as a fraction of
  current equity (fixed-fractional compounding), after settlement. No withdrawals are made by the
  platform (GR-02).

