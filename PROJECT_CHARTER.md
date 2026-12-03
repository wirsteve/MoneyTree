# Project Charter — MoneyTree Autonomous Trading Platform (compounding-first)

| Field | Value |
|---|---|
| Document owner | Lead architect (Claude Code), on behalf of the platform owner |
| Sponsor / owner | Platform owner (sole user, sole approver) |
| Status | **Draft v0.2 — compounding-first objective (ADR-015), awaiting owner acknowledgement** |
| Created | 2026-12-03 |
| Related | `REQUIREMENTS.md`, `ARCHITECTURE.md`, `RISK_REGISTER.md`, `DEVELOPMENT_ROADMAP.md` |

## 1. Purpose

Build a personal, highly autonomous trading platform that **maximises sustainable compounded growth of a USD 150 starting balance** through consistent, repeatable, modest gains: high-probability opportunities with positive expectancy after all costs, frequent enough to compound, with few and small losses and a low probability of exhausting the account. The platform does the research, discovers opportunities and develops evidence-based strategies itself. The owner is not expected to become a trader; their involvement is management by exception.

**The objective is not to maximise profit per trade.** It is to maximise long-run account growth. As an
illustration: 25 consecutive account gains of 2% turn USD 150 into about USD 246, more than a single 50%
gain (USD 225). 2% is not a target, and no trade is assumed to succeed. Targets, stops, holding periods
and position sizes are outputs of research (`docs/research/METHODOLOGY.md`). We do not compete with
institutional high-frequency firms on speed. We look for exploitable, statistically demonstrated
opportunities and execute them systematically, without emotion.

The platform is for the owner's personal use in one dedicated, manually funded brokerage account. It is not a product, does not manage anyone else's money and does not give advice to anyone.

## 2. Objectives

| # | Objective | Measure of success |
|---|---|---|
| O1 | Preserve capital first | Realized max drawdown stays inside the owner-set limit (20% of starting capital; platform halts at the limit). Every selected strategy shows P(reaching the halt within 3 years) ≤ 5% at its size (G16) |
| O2 | **Maximise compounded account growth** | Median compounded account value (net of all costs) at the ruin-constrained size is the selection objective (CG-01). Live growth tracked against the validated expectation band; Sharpe/Sortino/Calmar and a passive benchmark reported with confidence intervals |
| O8 | Adapt to capital, never require deposits | Every proposed strategy is executable at current equity (G18). Strategy families unlock by capital tier (`docs/STRATEGY_SELECTION.md` §4) |
| O3 | Statistical honesty | Every production strategy passes the out-of-sample, overfitting and cost-sensitivity gates in `VALIDATION_PLAN.md` before real money |
| O4 | Safety by construction | All non-negotiable guardrails (`REQUIREMENTS.md` §3) are enforced by deterministic code that the AI cannot modify or bypass in production |
| O5 | Owner time ≤ 15 minutes per week in steady state | Owner touches the system only for the daily summary, exceptions and approvals of strategy changes |
| O6 | Operates without the owner's computer or an open Claude session | Production runs on always-on hosted infrastructure with health monitoring |
| O7 | Independently reviewable | OpenAI Codex (or any reviewer) can verify architecture, calculations, security and evidence via `CODEX_REVIEW_GUIDE.md` |

**Not trading is an acceptable outcome.** If no strategy passes validation, or conditions fall outside every strategy's validated regime, the correct output is a cash position and a report explaining why.

## 3. Scope

### In scope
- Market research, dynamic opportunity discovery across a liquid universe, and options analytics (pricing, Greeks, implied volatility, regime).
- Compounding research: expectancy after costs, break-even win rates, optimal trade frequency and holding period, ruin-constrained position sizing and reinvestment of realised gains (REQUIREMENTS §11).
- Fractional-share positions in liquid ETFs in the cash account (research now; live only after an owner-approved scope change of the desk guard, ADR-015).
- Strategy research, historical backtesting, independent validation and comparison.
- Deterministic execution of **owner-approved** strategy versions only.
- Position monitoring, exit management and expiration/assignment avoidance.
- A deterministic, independent pre-trade risk and compliance gate.
- Performance analytics, strategy degradation detection and automatic suspension.
- Continuous improvement research that **proposes** changes; it never deploys them by itself.
- Mobile-first command center, daily executive summary, notifications and emergency shutdown.
- Documentation and evidence suitable for independent review.

### Out of scope (explicitly prohibited)
- Deposits, withdrawals, bank transfers or any movement of money in or out of the account.
- Access to, or trading in, any other account.
- Margin, borrowing, short stock, naked/uncovered options, or any position whose worst-case loss is not known at order entry.
- Unofficial or reverse-engineered brokerage APIs, scraping, or circumventing broker controls.
- Managing money for anyone else, giving advice to others, or selling signals.
- Letting an AI model place orders directly or change production risk limits.
- Cryptocurrency, futures and forex (may be reconsidered by a future charter amendment).

## 4. Stakeholders and roles

| Role | Held by | Responsibilities |
|---|---|---|
| Owner / sponsor | The owner | Funds the account manually; sets risk appetite and capital; approves the charter, risk limits and each production strategy version; holds the only live brokerage credentials; can halt everything at any time |
| Lead architect & engineer | Claude Code (development sessions) | Research, design, code, tests, documentation; prepares evidence and change requests; has **no** access to live credentials |
| Independent reviewer | OpenAI Codex (and/or a human reviewer) | Reviews architecture, code, calculations, security and evidence; findings tracked in `DECISION_LOG.md` |
| Production runtime | Deterministic services (no LLM in the order path) | Executes approved rules within limits; halts on anomalies |
| Research agents | AI agents in the research plane | Generate hypotheses, run backtests, draft reports; outputs are proposals only |
| Qualified professionals (as needed) | Tax advisor / broker support | Confirm tax treatment and account-level rules flagged in `RISK_REGISTER.md` |

## 5. Guiding principles

1. **Capital preservation over return.** A missed opportunity costs nothing; an unbounded loss can end the project.
2. **Deterministic safety, AI assistance.** AI researches and proposes. Deterministic, tested code decides and enforces.
3. **Defense in depth.** Every hard limit is checked in at least two independent places (strategy layer and the independent risk gate), and the broker's own controls are the third.
4. **Fail closed.** If data is stale, state is uncertain or a component is unhealthy, the system stops opening positions and alerts the owner.
5. **Evidence before money.** No strategy trades real money without documented, reproducible validation evidence and explicit owner approval of that exact version.
6. **Management by exception.** The owner hears from the system when something needs a decision or crosses a threshold; otherwise a daily summary.
7. **Reuse before build.** Use established, maintained, well-licensed libraries for pricing, statistics and data; build only what is specific to this platform.
8. **Everything versioned and reversible.** Code, configuration, strategy versions and limits are version-controlled with change history and rollback.
9. **Compounding first.** Judge every strategy by its effect on the account's long-run compounded growth after costs, with the probability of ruin stated alongside. Distinguish position returns from account returns. Never treat a high win rate, a fixed profit target or a popular strategy as evidence; challenge conventional assumptions empirically (`docs/research/METHODOLOGY.md` §6).

## 6. Constraints and assumptions

- Account: one dedicated cash (non-margin) account. Robinhood Agentic (MCP) account, margin deselected, reached through the official Agentic Trading MCP behind the MoneyTree guard (`DECISION_LOG.md` ADR-003).
- Starting capital: **USD 150** (owner decision, ADR-015). No further deposits will be made to suit a strategy. At this size, options are effectively unavailable (one cash-secured put on a USD 50 ETF needs about USD 5,000; one ATM SPY call about USD 1,000+). Fractional-share ETF strategies are the feasible set until a capital tier is reached.
- Historical data: options backtesting requires paid historical options data (estimated USD 0–100/month, see `SKILLS_INVENTORY.md` §4); this is an owner cost decision (OI-3).
- Hosting: an always-on host is required for unattended operation (estimated USD 10–40/month); owner cost decision (OI-4).
- The account's funded balance does **not** by itself cap the maximum loss (assignment, exercise and broker actions can create obligations); the platform must bound worst-case loss per position at order entry.
- Regulatory and tax interpretations in this repository are engineering notes, not legal or tax advice.

## 7. Success criteria for go-live (summary)

Production release (`DEVELOPMENT_ROADMAP.md` Phase 12) requires all of:
1. Operational qualification passed (all guardrail tests, failure-injection tests and kill-switch drills).
2. Performance qualification passed for at least one strategy (out-of-sample and overfitting gates).
3. Independent security and quality review completed with no open critical/high findings.
4. Broker integration validated against the broker's paper/sandbox or read-only mode, plus a minimum-size live shakedown (see `VALIDATION_PLAN.md` §8).
5. Owner sign-off on the risk limits file and the specific strategy versions.

## 8. Open items requiring owner input

| ID | Decision | Default proposed if owner is silent |
|---|---|---|
| OI-1 | Starting capital amount | **Resolved 2026-12-03: USD 150, no further deposits (ADR-015)** |
| OI-2 | Maximum tolerated drawdown before full halt | 20% of starting capital (hard halt, owner must re-enable). Now also the reference level for ruin-constrained sizing (G16) |
| OI-3 | Historical options data budget | Start with the lowest-cost credible source; see `SKILLS_INVENTORY.md` |
| OI-4 | Hosting budget and provider | Small managed VM, ~USD 10–25/month |
| OI-5 | Brokerage choice if Robinhood cannot support unattended deterministic execution | See `DECISION_LOG.md` ADR-003 |
| OI-6 | Notification channel (push app, SMS, email) | Push notifications via a self-hostable push service plus email fallback |

## 9. Approval

| Role | Name | Decision | Date |
|---|---|---|---|
| Owner | | ☐ Approved ☐ Approved with changes ☐ Rejected | |
