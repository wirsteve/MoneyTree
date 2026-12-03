# Development Roadmap

| Field | Value |
|---|---|
| Status | v0.1 — 2026-12-03 |
| Current phase | **Phase 1–2 complete (pending owner review) → Phase 3/4 next** |
| Principle | Each phase ends at a gate with evidence; the owner is involved only at gates marked 👤 |

Durations are working estimates for development effort with Claude Code doing the implementation, and depend on owner response times at gates and on data-vendor access.

## Phase overview

| # | Phase | Key deliverables | Exit gate | 👤 Owner involvement | Est. |
|---|---|---|---|---|---|
| 1 | **Discovery & feasibility** ✅ | Broker, data, library, regulatory and policy research; feasibility verdict | Research recorded with sources (`docs/research/`) | Read summary | done |
| 2 | **Skills acquisition & validation** ✅ | 2 custom skills (RED/GREEN tested), 2 vendored + verified skills, inventory, dev hardening | `SKILLS_INVENTORY.md` with evidence | — | done |
| 3 | **Requirements definition** | `REQUIREMENTS.md` v1.0 incl. owner's capital, limits, account mode | Owner sign-off | 👤 Decide OI-1…OI-6, ADR-003/004/008 | 1–2 d after decisions |
| 4 | **Architecture & technical design** | `ARCHITECTURE.md` v1.0, threat model, interface specs (BrokerAdapter, OrderIntent, Decision, StrategySpec, events schema), limits-file schema | Codex architecture review, no open high findings | — | 3–5 d |
| 5 | **Infrastructure** | Repo/CI hardening (branch protection, protected deploy environment), Docker Compose stack, PostgreSQL event store, secrets handling, command-center skeleton with passkeys + kill switch, notifications, external dead-man monitor, IQ checks | IQ passes on a staging host; kill-switch drill on staging | 👤 Create hosting account, approve cost, enrol passkey | 1–2 wk |
| 6 | **Brokerage integration** | `BrokerAdapter`, `SimulatedBroker`, `TradierBroker` (sandbox), contract tests, reconciler, settled-cash ledger | Contract tests pass on simulator + sandbox; full order-lifecycle matrix | 👤 Open broker account, create sandbox token (dev) | 1–2 wk |
| 7 | **Strategy research & backtesting** | Data lake (vendor ingest + quality checks), analytics library cross-validated vs QuantLib/vollib, event-driven backtester reusing production code, validation gates G1–G15, first candidate strategies for both account modes | At least one strategy passes all gates, or documented "no strategy qualifies" | 👤 Approve data spend; review evidence; **choose account mode** with evidence | 3–5 wk |
| 8 | **Risk-control implementation** | `riskgate` complete (all GR checks, ceilings, signed approvals), position-manager exit/expiry/ex-div/pin rules, kill-switch modes, auto-suspension | 100% branch coverage, property tests, guardrail catalogue (VALIDATION_PLAN §4.1) green | 👤 Approve limits file (hash) | 2–3 wk (parallel with 7) |
| 9 | **Operational qualification** | Failure-injection suite, replay parity, runbooks (outage, re-auth, assignment, restore), drills | OQ report: every failure mode ends safe | — | 1–2 wk |
| 10 | **Performance qualification** | Strategy validation reports; R1 shadow mode (10 trading days, live data, no orders) | Shadow parity; daily summaries delivered | 👤 Approve strategy version(s) | 2–3 wk |
| 11 | **Independent security & quality review** | Codex review using `CODEX_REVIEW_GUIDE.md`; ToB `differential-review`/`sharp-edges`; dependency and secrets audit; fixes | No open critical/high findings | — | 1 wk |
| 12 | **Controlled production release** | R2 one-contract shakedown (≤ USD 100 max loss per position) → R3 ramp 25/50/100% | Release reports signed off at each step | 👤 Fund account; connect production token on host (never via AI); sign off each step | 4–8 wk elapsed |
| 13 | **Continuous monitoring & improvement** | Scheduled research agent proposals (API key), monthly strategy review, quarterly broker/regulatory review, risk register upkeep | Ongoing | 👤 Daily summary; approvals by exception | ongoing |

Phases 7 and 8 run in parallel once Phase 6's interfaces exist. Real money is first at risk in Phase 12.

## Immediate next steps (Phase 3–4), in order
1. Owner answers the decisions in `PROJECT_CHARTER.md` §8 and ADR-003/004/008 (see summary in the session report).
2. Finalise `REQUIREMENTS.md` v1.0 with concrete limit values; write the limits-file schema and example (`config/limits.example.yaml`).
3. Define core types in `moneytree.common` (instruments, legs, `OrderIntent`, `Decision`, reason codes, money/Decimal policy) test-first.
4. Write `docs/threat-model.md`.
5. Request Codex architecture review.

## Current track (ADR-013/014): cloud trading desk
Built and tested: guard with desk-mode and cross-run state; Black-Scholes/IV; deterministic desk planner
(exits, CSP screening, guard pre-check); daily report section. Next, in order:
1. Owner connects Robinhood (`docs/owner/connect-robinhood.md`). A read-only session then pins the tool
   schemas, maps Robinhood field names in the guard, and validates the planner on real chains.
2. Universe decision (CR-2026-12-03-desk-universe), using real liquidity data.
3. Earnings-date filter and holiday calendar for the planner; replay tests on captured snapshots.
4. Shadow runs: scheduled desk runs with orders disabled, 10 trading days (ADR-012 R1).
5. Owner go-live steps (merge, settings, desk environment, schedule). Live trading only after
   validation and the owner's explicit authorisation.

## Compounding-first research track (ADR-015, started 2026-12-03)
Done: compounding/ruin engine, short-horizon settled-cash backtester, study v2 (pre-registered; **no
strategy qualifies**; near-misses C2 and M1 fail only G4; lockbox sealed), exploratory study E1, spread
calibration, `compounding-research` skill. Next, in order:
1. Pre-register study v3: idle cash earns the T-bill rate (with the T+1 switching cost); RSI(2) on a
   pre-declared, liquidity-filtered universe with history from 1993; C2 core + M1 overlay as one
   portfolio; G8 horizon aligned with G16. The trial count carries over (N = 11 + new).
2. Discovery scanner (CG-09): conditional-expectancy screen of pre-declared signal families over the
   liquid ETF universe, as research output feeding pre-registrations.
3. If a version selects a strategy and its lockbox passes: draft the change request extending the desk
   guard to fractional ETF dollar orders (sizing, settled cash, symbol allowlist, exits never blocked),
   then R1 shadow. Live trading only after the owner's authorisation.

## Owner actions available now (optional, each a few minutes)
- **OA-5 (updated)** Connect Robinhood from a browser, no install needed: `docs/owner/connect-robinhood.md`.
- **OA-7** Tell Claude which Claude plan you use (Pro/Max consumer or Team/Enterprise). Under ADR-011 the consumer terms prohibit relying on Claude to buy or sell securities. Robinhood lists Claude as a supported client, but this is your call.
- **OA-1** Replace `.claude/settings.json` with `trading-desk/settings.proposed.json` (adds the guard hook, fixes `./` → `/`, lifts the blanket order deny; the AI is denied edits to this file by design).
- **OA-6** Merge the trading-desk branch to `main` (opening orders stay disabled until the guard is on `main`).
- **OA-8** Approve CR-2026-12-03-etf-buys (apply its patch, then merge): this is what lets the desk buy SPY (ADR-017).
- **OA-9** Approve the desk environment (`MONEYTREE_DESK=1`) and the weekday desk schedule when Claude proposes them.
- **OA-2** Disable unrelated Claude plugins/connectors for MoneyTree sessions (R-34).
- **OA-3** Enable GitHub branch protection on `main` requiring your review, so AI-authored changes cannot merge without you.
- **OA-4** Book a tax-advisor conversation before Phase 12 (R-42/R-43).
