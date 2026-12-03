# Decision Log

Architecture Decision Records (ADRs) and review findings. Newest decisions are appended; superseded decisions are marked, never deleted.

Status values: **Accepted** (made by the architect within delegated authority) · **Proposed — owner decision** (material; awaiting owner) · **Superseded**.

| ADR | Title | Status |
|---|---|---|
| 001 | Separate research, validation, approval and production planes; no AI in the order path | Accepted |
| 002 | Python 3.13, uv, strict typing, enforced architecture contracts | Accepted |
| 003 | Broker: Robinhood Agentic Trading MCP, cash account, behind the MoneyTree guard | **Accepted — owner decision 2026-12-03** |
| 004 | Market data sources | **Proposed — owner decision (cost)** |
| 005 | Custom event-driven options backtester sharing production code | Accepted |
| 006 | PostgreSQL append-only event log + Parquet/DuckDB data lake | Accepted |
| 007 | Command center, authentication and notifications | Accepted (provider cost ≤ USD 10/mo) |
| 008 | Hosting and deployment | **Proposed — owner decision (cost)** |
| 009 | Independent risk gate as separate process with signed approvals and hard ceilings | Accepted |
| 010 | Minimal skill set: two custom, two vendored | Accepted |
| 011 | LLM usage boundaries and Anthropic terms | Accepted (owner to note) |
| 012 | Controlled release replaces extended paper trading | Accepted |
| 013 | Trading desk: Claude trades through Robinhood MCP, guarded by a hook | Accepted (owner-directed) |
| 014 | Cloud desk: claude.ai connector, desk-mode environment, deterministic plan | Accepted (owner approvals pending) |
| 015 | Compounding-first objective at USD 150 starting capital | **Accepted — owner decision 2026-12-03** |
| 016 | Third-party trading skills: adapt ideas into a MoneyTree skill, vendor none | Accepted |

---

## ADR-001 — Plane separation; no AI in the order path
**Date:** 2026-12-03 · **Status:** Accepted
**Context.** The owner requires that safeguards be enforced by deterministic software independently of the AI and that the AI cannot bypass or modify production safeguards. Anthropic's Usage Policy treats personalised investment recommendations as high-risk but excludes "applying fixed rules with no model judgment" and "carrying out a decision a person already made". Anthropic's Consumer Terms prohibit relying on the consumer services to buy or sell securities.
**Decision.** Four planes (ARCHITECTURE §3). Production contains no LLM SDK and cannot import the research plane (import-linter, verified to catch violations). AI output reaches production only as an owner-approved, independently validated, versioned strategy spec deployed by an owner-approved release.
**Consequences.** Strategies must be expressible as deterministic rules. Adaptive behaviour comes from research proposals, not runtime AI judgment. Slower iteration, much smaller blast radius.

## ADR-002 — Language and tooling
**Date:** 2026-12-03 · **Status:** Accepted
**Decision.** Python 3.13 (constrained < 3.14 by ruptures/hmmlearn wheels), uv with committed lockfile, mypy strict, ruff, pytest + hypothesis, import-linter, bandit, pip-audit, GitHub Actions CI. `Decimal` for money in the order path.
**Rationale.** Best ecosystem for quantitative finance; reference libraries (QuantLib, vollib) have Python bindings; strict typing and contracts make the code reviewable.

## ADR-003 — Broker and account mode
**Date:** 2026-12-03 · **Status:** Accepted — owner decision

**Owner decision (supersedes the Tradier recommendation below).** Use Robinhood's official Agentic Trading MCP (`https://agent.robinhood.com/mcp/trading`) with a dedicated Robinhood Agentic (MCP) account, funded manually, margin agreement **deselected** (cash). This is the integration Robinhood built for external agents, and Claude is a listed client. Consequences:
- **Account mode: cash (Option A).** Robinhood MCP is single-leg only and agentic accounts don't offer margin borrowing, so the strategy set is long calls/puts and cash-secured puts.
- **The MoneyTree guard sits between the agent and Robinhood.** The agent connects to a MoneyTree MCP endpoint, not to Robinhood directly. The guard holds the Robinhood OAuth token, passes read tools through, and runs every order tool through the deterministic risk gate first (GR-*). The agent never holds the Robinhood token, so it can't bypass the checks. The exercise, equity-order and account-scope rules are enforced in the guard.
- **Robinhood's own controls are kept on top:** a separate account as the capital cap, a push notification for every trade, a one-tap disconnect in the Robinhood app (kill path c), and the trade-approvals toggle (on during the first live steps, off once validated).
- The tool schemas are captured on the owner's first login and pinned. Contract tests flag any change to Robinhood's tools and halt trading.

The original analysis follows for the record.
**Context.** Robinhood is the owner's preferred broker. Research (sources in `docs/research/broker-and-regulatory-2026-12-03.md`):
- Robinhood's sanctioned path is the **Trading MCP** (hosted MCP server, OAuth 2.1 + refresh token, launched in beta 2026-05-27, options added later in 2026) trading into a dedicated "Agentic (MCP)" account.
- It **cannot place multi-leg options orders**, has **no order modify**, **no sandbox**, **no published API reference, rate limits or token lifetime**, a **single all-powerful OAuth scope** that also grants **read access to all of the owner's Robinhood accounts**, and "certain trades may still require your approval" even with approvals off (unspecified).
- Customer Agreement (rev. 2026-11-02) §29.1: "You may not use the API Package or develop Licensee Products without Robinhood's express written consent"; §29.8 frames the product around *AI* agents. Whether a deterministic, non-AI program calling the MCP is permitted is unclear.
- There is no official Robinhood REST API for equities/options; unofficial libraries (e.g. robin_stocks) are excluded (BR-01).
- **Independently verified:** pure **cash accounts do not permit option spreads** at Robinhood, Tradier or tastytrade — only long calls/puts, covered calls and cash-secured puts. Defined-risk spreads require a margin-approved account everywhere researched. (A research agent initially reported otherwise for Tradier; Tradier's own help centre contradicts it.)

**Decision part 1 — broker (recommended).** Do **not** use Robinhood as the execution venue now. It cannot meet BR-02 – BR-04 reliably and its terms are ambiguous for this use. Proposed primary: **Tradier** (documented REST API, personal access token suitable for unattended servers, sandbox, multi-leg orders, order modify, real-time options data for account holders, ~USD 10/mo Pro plan with USD 0 equity-option commissions; Greeks/IV only hourly, so we compute our own). Fallback: **tastytrade** (non-expiring OAuth refresh tokens, sandbox, options-centric API). The adapter interface (ARCHITECTURE §5) keeps the choice reversible. Robinhood is re-evaluated quarterly; it becomes viable if it publishes an API reference, scoped/read-only tokens, multi-leg support and written consent for non-AI clients.
Open verification before committing: Tradier personal-token expiry, index-option fees, and that a dedicated login can be limited to this one account.

**Re-assessment note (2026-12-03, after owner raised the endpoint).** The architect independently re-read Robinhood's public OAuth metadata (`/.well-known/oauth-protected-resource/mcp/trading`, `/.well-known/oauth-authorization-server/mcp/trading`): one scope only (`internal`), public clients, authorization-code + refresh-token grants — confirming there is no read-only or trade-limited credential. **If the owner chooses Option A (cash mode), the multi-leg limitation is not binding**, since cash accounts cannot hold spreads anywhere. Robinhood would then remain blocked only by: (1) Customer Agreement §29.1 written consent for a non-AI program, (2) no sandbox, (3) undocumented schemas, rate limits and token lifetime, (4) unspecified forced manual approvals, (5) a credential that can read all the owner's Robinhood accounts. Items 1 and 4 can be resolved by asking Robinhood in writing; if they are, Robinhood becomes a reasonable cash-mode venue behind the same `BrokerAdapter` interface (a deterministic MCP client, never an AI agent).

**Decision part 2 — account mode (owner must choose).**
| | Option A — Cash mode (default until decided) | Option B — Defined-risk mode |
|---|---|---|
| Account | Pure cash account | Margin-approved account, software forbids any borrowing |
| Structures | Long calls/puts; cash-secured puts | A + vertical spreads and iron condors on **European cash-settled index options (XSP/SPX)** only |
| Worst case per position | Long: premium. CSP: strike × 100 − premium (large) | Width × 100 − credit (small, fixed) |
| Capital needed per position | CSP on a USD 50 ETF ≈ USD 5,000 | USD 5-wide XSP spread ≈ USD 500 |
| Assignment risk | Early assignment on CSPs possible (handled by GR-07) | None (European, cash-settled) |
| Fits charter as written? | Yes | **No** — requires amending "never use margin" to "never borrow; margin approval only to permit fully cash-collateralised defined-risk spreads" |
| Architect's view | Safe and compliant, but the strategy space is narrow: long options tend to carry negative expected value; CSPs carry large (though fully collateralised) tail losses and need more capital | Better risk shape per dollar and the most researched systematic options strategies; residual risks: broker margin mechanics, the account *could* borrow if software failed (mitigated by GR-03 halt on any debit and by the broker's own buying-power checks) |

**Recommendation.** Build for both (the risk gate is mode-aware); run Phase 7 research on both strategy sets; owner decides with backtest evidence in hand. Until then the platform is configured for Option A.

## ADR-004 — Market data  ⚠️ Proposed — owner decision (cost)
**Decision.** Historical: **ThetaData Options Standard** (USD 80/mo; tick NBBO from 2016, IV + first-order Greeks) as primary; **ORATS Delayed** (USD 199/mo) for one to two months as an independent cross-check and for 2007–2015 history, or a one-off historicaloptiondata.com purchase. Live: broker real-time quotes and chains; our own IV/Greeks. Estimated USD 80–130/mo steady state + ~USD 400 one-off.
**Rejected.** Alpaca (history from 2024 only), Massive/Polygon (NBBO only at USD 199 tier), Databento as primary (no Greeks, pay-per-byte), Cboe DataShop (opaque, expensive — revisit if audit-grade SPX data is needed).
**Open checks.** ThetaData index add-on price, local-archive rights, delisted-underlying coverage.

## ADR-005 — Custom options backtester
**Date:** 2026-12-03 · **Status:** Accepted
**Context.** No maintained open-source engine models multi-leg US options realistically end to end: NautilusTrader has spreads and expiry settlement but no early assignment and is mid-2.0 migration (LGPL); QuantConnect LEAN is the most complete but is C#, ties data to its cloud and shows spurious index-option assignments; optopsy (AGPL) is EOD-only with no assignment model; backtrader is unmaintained.
**Decision.** Build a deterministic event-driven backtester on Parquet/DuckDB that **reuses production code** — strategy modules, position-manager exit rules and `riskgate` — so validated behaviour equals production behaviour. Use optopsy/LEAN only for independent sanity checks. Re-evaluate NautilusTrader once 2.0 is stable.

## ADR-006 — Persistence
**Decision.** PostgreSQL for operational state with an append-only event table (UPDATE/DELETE revoked for application roles) and derived state rebuilt from events; Parquet + DuckDB for historical research data. Nightly encrypted off-host backups.
**Rationale.** Multiple processes write concurrently; strong audit requirements; seven-year retention.

## ADR-007 — Command center, authentication, notifications
**Decision.** FastAPI with server-rendered HTML/HTMX as an installable PWA (no SPA build chain); passkey (WebAuthn) login; reachable only over the owner's private Tailscale network (free personal tier) — no public dashboard. One public endpoint accepts only signed, single-use kill actions from notifications. Push notifications via **ntfy** (self-hostable, action buttons) or Pushover (USD 5 one-off) with email fallback for critical alerts.
**Rationale.** Minimal attack surface, mobile-first, no app-store development, kill switch works from a lock-screen notification.

## ADR-008 — Hosting and deployment  ⚠️ Proposed — owner decision (cost)
**Decision.** One small VM in a US-East region (2 vCPU / 4 GB; ~USD 10–25/mo, provider chosen in Phase 5), Docker Compose with one container per component, read-only filesystems, outbound allowlist, host-level encrypted secrets; external dead-man heartbeat service (free tier) so host death alerts the owner; deploys only from tagged releases approved by the owner in a protected GitHub environment; automatic rollback when IQ checks fail.
**Rejected.** Serverless (awkward for long-lived reconciliation and stateful order handling); the owner's own computer (violates OX-06); Kubernetes (operational burden).

## ADR-009 — Independent risk gate
**Decision.** Separate package, process, container and OS user. Pure check functions; three limit layers (code ceilings ≥ owner-approved limits ≥ strategy limits); Ed25519-signed, 30-second, intent-hash-bound approvals verified by the executor, which also re-checks ceilings; fail-closed kill state; can tighten but never loosen limits automatically.
**Rationale.** A defect or compromise in strategy or execution code cannot produce an order the gate did not approve; the executor cannot forge approvals.

## ADR-010 — Skill set
**Decision.** Adopt only: `options-backtest-integrity` and `guardrail-change-control` (custom, RED/GREEN-tested with subagents), Trail of Bits `property-based-testing` and `differential-review` (vendored at a pinned commit after full review), plus the already-present superpowers plugin and built-in review commands. Reject all broker MCPs for AI use. Details and evidence: `SKILLS_INVENTORY.md`.
**Rationale.** Project conventions belong in `CLAUDE.md` and mechanical rules in CI; skills are reserved for judgment-heavy disciplines where baseline agents demonstrably failed.

## ADR-011 — LLM usage boundaries
**Decision.** LLMs are used for development and research only. Any scheduled/automated research agent uses an Anthropic **API key under the Commercial Terms**, not a consumer subscription (Consumer Terms §3 prohibit relying on the consumer services to buy or sell securities and prohibit automated access other than via API key). LLM output never reaches production except as owner-approved, independently validated strategy versions.
**Owner note.** Anthropic's Usage Policy (effective 2026-11-12) classes personalised investment recommendations as high-risk, requiring meaningful review by a qualified person. Our design keeps decisions deterministic and owner-approved, which aligns with the policy's exclusions; the owner should be aware that the owner is the human reviewer of strategy approvals.

## ADR-012 — Controlled release instead of extended paper trading
**Decision.** VALIDATION_PLAN §8: 10-day shadow mode (no orders), then a one-contract live shakedown with ≤ USD 100 per-position max loss, then a 25/50/100% sizing ramp, each with owner sign-off.
**Rationale.** The owner does not require extended paper trading; these short steps validate what backtests and sandboxes cannot (real fills, fees, broker rejects, settlement timing, notifications) at minimal cost.

## ADR-013 — Trading desk: Claude trades through Robinhood MCP, guarded by a hook
**Decision.** Following how Robinhood's agentic users run it (owner-supplied setup, 2026-12-03): Claude Code is the agent, connected to `agent.robinhood.com/mcp/trading`, with rules in `trading-desk/CLAUDE.md`. A Claude Code PreToolUse hook (`src/riskgate/hook.py`) runs the deterministic guard (`src/riskgate/guard.py`) on every MCP call and blocks anything outside `trading-desk/limits.toml` (clamped by hard ceilings in code). Opening orders are refused unless the guard code, limits and settings match `origin/main`, so only owner-merged safeguards can trade. Exercise and money movement are always blocked; closing orders always pass the kill switch.
**Rationale.** The owner chose Robinhood's agentic product. CLAUDE.md text alone is not reliably followed; a hook is enforced by the harness, not by the model. Robinhood's own controls (separate cash account, approvals, notifications, one-tap disconnect) are the outer layer.
**Limits.** A session with shell access could in principle bypass local checks; the `origin/main` check, harness hook snapshotting and Robinhood-side controls are the backstops. Hooks only run in Claude Code (CLI, desktop Code, cloud), not in the plain Claude chat app, so the desk must run from Claude Code. Daily-count and duplicate state live in `trading-desk/logs/guard.jsonl` on the machine running the desk: run the desk from one place. Robinhood's tool input schema is unpinned until first login; until then the guard blocks any order it cannot read.

## ADR-014 — Cloud desk: claude.ai connector, desk-mode environment, deterministic plan
**Date:** 2026-12-03 · **Status:** Accepted (architect); owner approvals pending for the environment, schedule and merge
**Context.** The owner has no local Claude install, so ADR-013's "connect with `claude mcp add` on a PC" path is unavailable. Claude Code cloud sessions run hooks, read claude.ai connectors at session start, and can be started on a schedule. Three gaps appear in the cloud: (1) the Robinhood connector is attached to every session, including development sessions; (2) each run starts from a fresh clone, so the guard's daily count and duplicate history would reset; (3) ADR-013 still leaves trade selection to model judgment, against ADR-001's intent.
**Decision.**
1. **Connector.** The owner adds Robinhood as a claude.ai custom connector named "Robinhood" (`docs/owner/connect-robinhood.md`). Tool names become `mcp__Robinhood__*`, which the guard recognises.
2. **Desk mode.** The guard blocks every Robinhood write tool unless the hook process has `MONEYTREE_DESK=1`. Only a dedicated "MoneyTree Desk" cloud environment sets it. A session cannot change its hook's environment from Bash, so development sessions cannot trade even after `settings.proposed.json` lifts the blanket deny.
3. **Cross-run state.** Desk runs publish `trading-desk/logs/` to the `desk-state` branch (`hook.py --publish`, git plumbing, working tree untouched). Before any `place_*`, the hook fetches that branch and merges its records into the daily-count and duplicate checks. If the history cannot be read, opening orders are blocked (fail closed).
4. **Deterministic plan.** The agent only gathers data into a snapshot and executes `python -m moneytree.desk plan`. Code decides exits (GR-07 deadline, 21 DTE, 50% profit, ±50% long) and CSP entries (30–45 DTE, 0.20–0.30 delta from our own IV, ≤ 10% spread, collateral within limits and free settled cash). Every proposed order is pre-checked with `riskgate.decide`. Long options are no longer opened (no validated edge; tightening).
5. **Scheduling.** Two weekday scheduled tasks in the desk environment: an entry/management run mid-morning and a management run around 15:00 ET (the GR-07 cut-off is 15:30). Push notifications carry "OWNER ACTION" summaries (OX-04, management by exception).
**Consequences / limits.** If a run fails to publish, the next run undercounts that run's opens. The bound is one run's opens, and the separate funded account caps the loss. Holidays are not modelled in the expiry deadline; a holiday only makes the deadline fire earlier. The planner trusts the agent's transcription of Robinhood data. Mitigations: strict parsing, a staleness check, and the guard re-checking every order at call time.
**Owner-level issues raised (not decided by the architect).** (a) ADR-011 / Anthropic Consumer Terms §3: if the owner's Claude plan is a consumer plan, scheduled trading through it may conflict with the terms. The owner must confirm the plan type or accept the risk. (b) With `max_csp_collateral_usd = 2500`, CSPs on SPY/QQQ/IWM are impossible, so the desk can do nothing useful until the universe or limits change (CR-2026-12-03-desk-universe).

## ADR-015 — Compounding-first objective at USD 150 starting capital
**Date:** 2026-12-03 · **Status:** Accepted — owner decision (owner's statement of philosophy, this session)
**Owner decision.** Starting capital is **USD 150** (resolves OI-1). No further deposits will be made to suit a
strategy. The objective is to **maximise sustainable compounded account growth**: consistent, repeatable,
modest gains with positive expectancy after all costs, few and small losses, and a low probability of
exhausting the account. It is not to maximise profit per trade. 2% is an illustration, not a target.
Example: 25 account gains of 2% turn USD 150 into about USD 246, more than one 50% gain (USD 225).
**Architect's translation into rules** (REQUIREMENTS §11, CG-01 – CG-10):
1. **Objective function:** expected log growth of the account (median compounded wealth), net of costs,
   subject to P(equity ever ≤ 80% of start within three years) ≤ 5%. Sharpe, win rate and per-trade
   profit are reported, not optimised.
2. **Sizing comes from ruin risk.** By the growth-security frontier, a 5% chance of ever touching the 20%
   halt allows about 0.14× full Kelly. At full Kelly the chance is about 80%. Exposure is derived per
   strategy by resampling (study v2).
3. **Execution realism is part of the strategy:** settled cash (T+1), USD 1 minimum dollar orders,
   fractional ETF shares, spreads and slippage on both sides.
4. **Strategy set follows capital (capital tiers, `docs/STRATEGY_SELECTION.md`).** At USD 150, options are
   effectively unavailable: one ATM SPY call costs about USD 1,000+, and a CSP needs strike × 100.
   Fractional-share ETF strategies are the feasible set. Options are re-evaluated automatically when equity
   crosses a tier.
5. **ETF share purchases are outside the desk guard today** (GR-06 covers options only). Trading a
   selected ETF rule needs an owner-approved scope change (a change request is drafted only once a rule
   passes validation; study v2 selected none). Live trading stays
   disabled until validation passes and the owner authorises it.
**Result of study v2 (same day):** no candidate passed every gate. The lockbox was not opened. The
outcome is "no strategy qualifies: preserve capital" (`evidence/strategies/small-account-v2/20261203T153732Z/`).
**Consequences.** Study v2 replaces v1 (never run) and adds trials. The charter, requirements, validation
plan (G16–G18), architecture and methodology are updated. The desk's CSP planner stays as is, but it is
idle at this capital (RF-007).

## ADR-016 — Third-party trading skills: adapt, don't vendor
**Date:** 2026-12-03 · **Status:** Accepted
**Context.** The owner asked to add skills from jakeschincariol/trader-skill, jakeschincariol/day-trader-skill,
zubair-trabzada/ai-trading-claude and staskh/trading_skills. Each was cloned at a pinned commit into an
isolated scratch directory and read in full by two independent reviewers. Nothing was executed.
Evidence: `SKILLS_INVENTORY.md` §1.6.
**Findings.**
- jakeschincariol (both, MIT): clean standard-library code, about 465 tests, no hooks. But `trader-broker`
  makes Claude call Alpaca/IBKR order tools directly, with keys in the desktop config. The "yes" check is
  passed by the AI itself, so it is not independent. The SKILL.md files tell the AI to choose and place
  orders.
- zubair-trabzada (MIT): prompt templates only. Every number comes from WebSearch (prompt-injection
  surface). "Trade Score" and "Strong Buy" are LLM judgement presented as quantitative. Installs globally
  via `curl | bash`. No tests. A wrong probability-of-profit formula (credit/width).
- staskh (MIT): active, tested. But its IBKR MCP exposes `placeOrder` behind an AI-settable `execute`
  flag. Correlation is computed on price levels (a bug). Earnings lookup fails open. Installs are unpinned.
**Decision.** Vendor none of them. Adapt the sound ideas into a new project skill `compounding-research`
(RED/GREEN tested) and into MoneyTree's own code:
- break-even 1/(1+R) and stop-first intrabar ordering → `growth`, `research.e1_targets`
- min-of-limits integer-cent sizing → CR for the ETF sleeve
- completed-bar discipline → `strategies.swing`
- fail-closed event calendar (FOMC/earnings) → backlog, inverted from staskh's fail-open design
- risk-rule catalogue with "exits are never blocked" → already the guard's principle; the catalogue is
  noted for the ETF guard
**Why this is safe.** MoneyTree's rule that AI never selects or submits orders outside the deterministic
desk (ADR-001/013/014) is incompatible with the broker skills as written. Adapting ideas leaves no
third-party code in any order path.

---

## ADR-017 — Owner-directed live trial: M1 on SPY at the ruin-constrained size
**Date:** 2026-12-03 · **Status:** Proposed. Takes effect when the owner merges CR-2026-12-03-etf-buys to `main`.
**Context.** The owner directed: "you will be auto day trading without me, figure it out", with any
instrument and USD 150. Study v2 found no strategy that passes every gate. The near-misses C2 and M1
fail only G4. At USD 150, only fractional-share ETFs are feasible.
**Decision.**
- The desk runs M1 (RSI(2) pullback, SPY) live through `moneytree.desk.etf`, unchanged from the
  pre-registration.
- Size: k = 0.33 of equity, from settled cash only; at most one position.
- New positions halt at USD 120 (G16).
- Each desk run executes the plan once, shortly after the open.
- The guard change that permits the buys is a change request (CR-2026-12-03-etf-buys). The owner applies
  and merges it; the AI does not apply it (guardrail-change-control). This keeps "a person turns this on"
  true.
**Not "day trading".** No tested rule has an intraday edge. In a cash account, a dollar can buy only once
per settlement cycle, so intraday round trips would mostly sit idle waiting for T+1. M1 holds about 2.5
days and trades about 8 times a year.
**Expectation, stated to the owner.** The three-year median is USD 153.84 (5th–95th percentile:
146.89–160.91) in backtest. Live results may be worse: the rule is unvalidated (G4), and
`VALIDATION_PLAN` §9 monitoring applies.
**Owner-level items.** ADR-011: automated trading through a consumer Claude plan may conflict with the
Consumer Terms (OA-7).

## Review findings log

| ID | Date | Source | Severity | Finding | Resolution |
|---|---|---|---|---|---|
| RF-001 | 2026-12-03 | Architect verification | High | Research agent claimed Tradier allows spreads in cash accounts; Tradier's help centre says spreads require margin | Corrected in ADR-003; account-mode decision escalated |
| RF-002 | 2026-12-03 | Skill review | Medium | Vendored `differential-review` delegated to an uninstalled agent and two uninstalled skills | Marked local adaptation section added (SKILLS_INVENTORY §6) |
| RF-003 | 2026-12-03 | Skill review | Medium | `guardrail-change-control` allowed "bug fixes" to checks, a loophole for loosening | Added test-for-loosening rule |
| RF-004 | 2026-12-03 | Settings review | Low | `./`-anchored deny rules depend on session working directory | Owner action OA-1 |
| RF-005 | 2026-12-03 | Architect (cloud reassessment) | High | In cloud runs the guard's daily count and duplicate history reset every run; a claude.ai connector also reaches development sessions | ADR-014: git-backed state (fail closed) and desk-mode env gate |
| RF-006 | 2026-12-03 | Test (round-trip) | Medium | First `publish()` draft overwrote remote guard history with the local log before merging | Fixed before commit; `test_publish_and_read_back_roundtrip` |
| RF-007 | 2026-12-03 | Planner analysis | High | Watchlist SPY/QQQ/IWM is incompatible with the $2,500 CSP collateral limit: no CSP can ever qualify | CR-2026-12-03-desk-universe (owner decision) |
| RF-008 | 2026-12-03 | Skill review (ADR-016) | High | Three of four requested skill repos give an AI direct order-placement tools (Alpaca/IBKR) | Not vendored; ideas adapted only |
| RF-009 | 2026-12-03 | Exploratory study E1 | Info | On SPY 2005–2018, win rate moved from 16% to 93% with the same entries just by changing target/stop; 6 of 25 settings with > 80% wins lost money | Methodology: win rate never used as evidence of edge (CG-04) |
