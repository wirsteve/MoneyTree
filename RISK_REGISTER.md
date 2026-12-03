# Risk Register

| Field | Value |
|---|---|
| Status | v0.1 — 2026-12-03 |
| Review cadence | Every phase gate, after every incident, and monthly in production |
| Scale | Likelihood (L) and Impact (I): 1 = low … 5 = very high. Score = L × I. **≥ 15 high**, 8–14 medium, ≤ 7 low |

Scores are *residual* after the listed mitigations are implemented, with inherent scores in brackets. Mitigations reference requirement IDs so they are testable.

## 1. Financial and strategy risks

| ID | Risk | L | I | Score | Mitigations | Owner | Status |
|---|---|---|---|---|---|---|---|
| R-01 | **No real edge**: strategies look profitable in backtests because of overfitting, look-ahead or optimistic fills, and lose money live | 3 | 4 | 12 [20] | Validation gates G1–G15 (deflated Sharpe, PBO, lockbox, cost stress); `options-backtest-integrity` skill; backtest reuses production code; controlled release R1–R3; live degradation monitoring | Architect | Open |
| R-02 | **Tail/gap loss**: overnight gap or volatility spike causes losses beyond expectations | 3 | 4 | 12 [20] | Defined-risk structures only (GR-06); per-position and aggregate max-loss limits (GR-10/11); stress gates G9/G10; drawdown hard halt | Architect | Open |
| R-03 | **Unintended exercise/assignment** creates stock positions or obligations | 2 | 4 | 8 [16] | Expiration cut-off, ex-dividend and ITM-short rules (GR-07); obligation check (GR-08); assignment handled as a defined state; European index options for multi-leg (ADR-003) | Architect | Open |
| R-04 | **Capital too small** for option structures: starting capital is USD 150 (ADR-015), so CSPs and most long options are infeasible | 5 | 2 | 10 | Capital tiers (CG-08); fractional-share ETF strategies at T0; no deposits assumed | Architect | Accepted (owner decision) |
| R-05 | **Strategy space constrained by cash account**: no spreads allowed in pure cash accounts at any broker researched; long-only options have weak expected value | 4 | 3 | 12 | ADR-003 Option B evaluation; research both strategy sets; "no trade" acceptable | Owner | **Needs owner decision** |
| R-06 | **Slippage/liquidity worse than modelled** | 3 | 3 | 9 | Liquidity minimums (GR-10); patient limit pricing (FR-10); cost-stress gate G3; slippage-based suspension (VALIDATION_PLAN §9) | Architect | Open |
| R-07 | **Strategy decay / regime change** | 3 | 3 | 9 | Regime declarations and filters (FR-03); sequential degradation tests; automatic suspension (FR-14) | Architect | Open |

## 2. Technology and operational risks

| ID | Risk | L | I | Score | Mitigations | Owner | Status |
|---|---|---|---|---|---|---|---|
| R-10 | **Duplicate or runaway orders** from retries, restarts or bugs | 1 | 5 | 5 [20] | Deterministic idempotency keys, query-before-retry, one working order per (strategy, underlying), order rate caps (GR-13/14); signed short-lived approvals (ADR-009); failure-injection tests | Architect | Open |
| R-11 | **Stale, wrong or partial market data** drives bad orders | 2 | 4 | 8 [16] | Freshness, consistency and completeness checks (GR-15, DR-04); price bands (GR-12); own IV/Greeks with vendor cross-check | Architect | Open |
| R-12 | **Reconciliation drift**: internal state disagrees with broker | 2 | 4 | 8 | Reconciliation every ≤ 5 min (FR-12); mismatch → halt (GR-17) | Architect | Open |
| R-13 | **Cash-account violation** (good-faith/free-riding) leads to a 90-day restriction | 2 | 3 | 6 | Own settled-cash ledger reconciled before each opening order (GR-04/05) | Architect | Open |
| R-14 | **Host or process failure** while positions are open | 2 | 4 | 8 | Watchdog + external dead-man alert; defined-risk positions; position-manager restarts first; runbook for manual close in broker app; broker-side kill path | Architect | Open |
| R-15 | **Kill switch fails** when needed | 1 | 5 | 5 [15] | Three independent paths (GR-16); fail-closed state; scheduled drills (VALIDATION_PLAN §4, R2) | Architect | Open |
| R-16 | **Backtest/production divergence** | 2 | 4 | 8 | Same code for both (ADR-005); replay parity tests; shadow mode R1 | Architect | Open |
| R-17 | **Broker API change, outage or deprecation** | 3 | 3 | 9 | Single adapter interface + contract tests (BR-05); fallback broker (tastytrade); manual-fallback runbook; daily health check | Architect | Open |
| R-18 | **Time/calendar errors** (holidays, early closes, DST, index-option 16:15 close) | 2 | 3 | 6 | Official exchange calendars; UTC internally; dedicated tests around DST and early closes | Architect | Open |
| R-19 | **Pricing/Greeks/IV model error** | 2 | 3 | 6 | Cross-validation vs QuantLib/vollib with tolerances; property tests (put-call parity, finite-difference Greeks) | Architect | Open |
| R-20 | **Credential expiry** stops trading at a bad moment | 2 | 3 | 6 | Expiry alerts ahead of time (BR-03); positions defined-risk; halt not unsafe | Architect | Open |

## 3. Security and AI risks

| ID | Risk | L | I | Score | Mitigations | Owner | Status |
|---|---|---|---|---|---|---|---|
| R-30 | **AI weakens or bypasses a safeguard** (directly, or via prompt injection from web/data content) | 1 | 5 | 5 [20] | No live credentials anywhere an AI runs (SR-01/02); import-linter contracts; owner-only merge and deploy; hash-bound limits approval (SR-03); `guardrail-change-control` skill (tested); deny rules in `.claude/settings.json` | Architect | Open |
| R-31 | **Broker credential compromise** | 2 | 5 | 10 | Token only in executor container on production host; outbound allowlist; least privilege; rotation runbook; broker-side revoke; dedicated broker login limited to this account | Owner + Architect | Open |
| R-32 | **Supply-chain compromise** (malicious dependency, skill or plugin) | 2 | 4 | 8 | Minimal dependencies, exact pins, lockfile, pip-audit + bandit in CI, skills reviewed and pinned (SKILLS_INVENTORY); production image built from lockfile only | Architect | Open |
| R-33 | **Command-center takeover** | 1 | 5 | 5 | Private network only, passkeys, signed single-use kill endpoint, audit log (SR-06/08) | Architect | Open |
| R-34 | **Unrelated plugins/connectors in the owner's Claude account** (accounting, commerce, email write tools) widen the injection/exfiltration surface of development sessions | 3 | 2 | 6 | Disable them for MoneyTree sessions (owner action); no secrets in dev environment | Owner | **Owner action** |
| R-35 | **Account-synced plugin changes** (superpowers is synced from the owner's account, not pinned by this repo) | 2 | 2 | 4 | Re-verify against pinned upstream after updates (SKILLS_INVENTORY §6) | Architect | Open |

## 4. Legal, regulatory, tax and policy risks

| ID | Risk | L | I | Score | Mitigations | Owner | Status |
|---|---|---|---|---|---|---|---|
| R-40 | **Robinhood MCP is young**: undocumented limits and token lifetime, no sandbox, some trades may force manual approval | 3 | 3 | 9 | Use it the way it's designed (an AI agent client); pinned schema contract tests; `SimulatedBroker` for testing; start with approvals on and one contract; halt and alert on unexpected tool responses | Architect | Open |
| R-41 | **Anthropic terms**: consumer-plan use in a trading decision path is prohibited; usage policy treats investment recommendations as high-risk | 1 | 3 | 3 | No LLM in production; research automation via API key; owner approves strategies (ADR-011) | Architect | Mitigated |
| R-42 | **Wash sales across the owner's other accounts** (incl. IRAs) defer losses unexpectedly | 3 | 2 | 6 | Trade journal; wash-sale warning across accounts the owner lists; tax advisor | Owner | **Needs tax advisor** |
| R-43 | **Tax treatment** (§1256 vs equity options, trader status, state tax) misunderstood | 2 | 2 | 4 | Tag positions by tax class; year-end export; tax advisor | Owner | **Needs tax advisor** |
| R-44 | **Regulatory change** (e.g. new FINRA intraday margin standard, broker house rules) | 2 | 2 | 4 | Quarterly review of rules; mode-aware guardrails | Architect | Open |
| R-45 | **Inadvertent adviser activity** if signals, code or management are later shared | 1 | 4 | 4 | Charter prohibits; counsel before any sharing | Owner | Mitigated |

## 5. Project risks

| ID | Risk | L | I | Score | Mitigations | Owner | Status |
|---|---|---|---|---|---|---|---|
| R-50 | **Recurring costs exceed value** at small capital (data + hosting ≈ USD 100–150/mo vs returns on a small account) | 3 | 3 | 9 | Cost reported daily (NFR-07); minimal paid services; owner decides OI-3/OI-4 knowing the break-even capital | Owner | **Needs owner input** |
| R-51 | **Owner unavailable** when an exception needs a decision | 3 | 2 | 6 | Safe defaults: halts keep managing exits; positions defined-risk; nothing requires owner action to stay safe | Architect | Open |
| R-52 | **Research claims accepted without verification** (e.g. a research agent's incorrect Tradier cash-spread claim, caught on 2026-12-03) | 3 | 3 | 9 | Verify pivotal facts against primary sources; record evidence in `docs/research/`; independent Codex review | Architect | Open |

## 5a. Compounding-first risks (ADR-015)

| ID | Risk | L | I | Score | Mitigations | Owner | Status |
|---|---|---|---|---|---|---|---|
| R-60 | **Negative-skew strategies**: high win rate, small targets and rare large losses look consistent until a tail event | 3 | 4 | 12 [16] | CG-04 (Wilson interval vs break-even); worst-trade and stress reporting; G16 resampling of the strategy's own returns; E1 evidence | Architect | Open |
| R-61 | **Overtrading / cost drag**: frequency multiplies spread and slippage, which are large relative to a USD 150 account | 3 | 3 | 9 | CG-03/CG-06; G3 at 2× slippage; live spread logging in R1 | Architect | Open |
| R-62 | **Good-faith or free-riding violation** in the cash account from buying with unsettled proceeds (90-day restriction) | 2 | 4 | 8 | Backtests and planner fund buys only from settled cash (GR-05); the one-day re-entry delay is part of every simulation | Architect | Open |
| R-63 | **Expectation gap**: validated edges at T0 are small (best near-misses about +2–4% a year at full size), so reaching higher tiers by compounding alone is slow | 4 | 2 | 8 | Owner sees medians and percentiles, not best cases; "no strategy" is acceptable; reinvestment per CG-10 | Owner | Open |
| R-64 | **Multiple-testing drift**: repeated study versions on the same history eventually "find" something | 3 | 4 | 12 | Cumulative trial count across versions in DSR (G4); lockbox opened once per version; pre-registration pushed before runs | Architect | Open |
| R-66 | **Unvalidated rule traded live** (M1 failed G4, ADR-017): the backtest edge may be luck | 3 | 2 | 6 | Ruin-constrained size (k = 0.33), one position, G16 halt at USD 120, owner-merged CR, monthly review against expectation bands | Owner | Open |
| R-67 | **Data transcribed by the desk agent** (bars and quotes copied from tool results) could be wrong | 3 | 3 | 9 | `etf.check_bars` (order, gaps, OHLC, 15% moves, staleness), quote within 5% of the last close and spread ≤ 50 bps, guard caps value; fails closed | Architect | Open |
| R-65 | **Third-party trading skills** route orders through AI-held broker tools (3 of 4 repos reviewed) | 2 | 5 | 10 | ADR-016: none vendored; ideas adapted only; SR-05 review | Architect | Mitigated |

## 6. Top risks requiring owner attention now
1. **R-63 — expectations at USD 150**: study v2 found no qualifying strategy; the near-misses would add only a few dollars a year (ADR-015).
2. **R-50 — cost vs capital** (OI-3, OI-4).
3. **R-34 — reduce the development surface** by disabling unrelated Claude plugins/connectors for this project.
4. **R-42 / R-43 — tax advisor** before live trading.
