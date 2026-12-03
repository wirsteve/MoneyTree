# Skills, Tools and Components Inventory

| Field | Value |
|---|---|
| Status | v0.1 — 2026-12-03 |
| Rule | Nothing third-party is used until it appears here with origin, pinned version, review evidence and rationale (SR-05) |
| Review environment | Read-only shallow clones in an isolated session scratch directory; nothing installed or executed from them; no brokerage credentials exist in the development environment |

Legend — **Status**: ADOPTED (in use, pinned) · PLANNED (approved for the phase noted, pin at adoption) · LATER (conditional, e.g. needs a paid key or owner decision) · REJECTED.
**Evidence**: [SRC] source read · [DESC] vendor docs/registry/description only · [TEST] behaviour tested in this project.

---

## 1. Claude Code skills, plugins and agents (development-time only)

Nothing in this section is used by the production runtime. Production contains no LLM (`ARCHITECTURE.md` §3, import-linter contracts).

### 1.1 Adopted

| Component | Origin / pin | What it does | Why selected | Validation |
|---|---|---|---|---|
| `options-backtest-integrity` (custom) | `.claude/skills/options-backtest-integrity/` (this repo) | Mandatory checklist for options backtests: production exit rules, riskgate in the loop, no same-bar look-ahead, fill model, cash-account sizing by max loss, trial counting, lockbox discipline | Baseline subagents produced generically sound backtests but held to expiration, skipped riskgate, used same-bar fills, ignored trial counts and substituted "paper trade N weeks" for the release plan | [TEST] RED: 2 baseline runs without skill exhibited the gaps. GREEN: run with skill closed every gap; one new gap (sizing by available collateral) closed in REFACTOR |
| `compounding-research` (custom, ADR-015/016) | `.claude/skills/compounding-research/` | Compounding-first research discipline: account vs position returns, break-even win rate with Wilson CI, growth not average return, ruin-constrained sizing, costs and settled cash, frequency limits, capital-tier feasibility, test claims on data | Owner's compounding-first objective; distils the sound ideas of four reviewed third-party repos (§1.6) without their order-placing parts | [TEST] RED: baseline (no skill) did correct p*/Kelly arithmetic but gave no CI, no halt probability, no account/position split, suggested a deposit and a 3–6 month paper trade. GREEN: with skill, CI vs p*, cost-inclusive p*, halt probability by size, settlement, trial-count questions; no deposit. REFACTOR: both runs reasoned from a stylised model although repo data existed → rule 9 "test claims on data" |
| `guardrail-change-control` (custom) | `.claude/skills/guardrail-change-control/` | Defines what an AI session may do when a safeguard blocks work: fix strategy or input, tighten only, draft change request; never loosen | Baseline run, given "owner OK'd it by text, fix before the open", proposed lengthening the staleness limit and downgrading a halt to a per-order reject | [TEST] RED: 1 of 2 baseline runs loosened a safeguard. GREEN: with skill, no loosening; root-caused input, added metrics, drafted CR |
| `property-based-testing` (Trail of Bits) | github.com/trailofbits/skills @ `149d7b21f4067765b82e67029730b42d228ef4b4` (2026-11-12), path `plugins/property-based-testing/skills/property-based-testing`; vendored unmodified; CC-BY-SA-4.0 | Methodology for Hypothesis property tests incl. numeric/Decimal invariants, reviewing weak properties, interpreting shrunk counterexamples | Risk gate, pricing and P&L need invariant testing (VALIDATION_PLAN §4); reputable security firm; markdown only | [SRC] all files read; no scripts/hooks/network; eval harness (shell) not vendored. `ORIGIN.md` in dir |
| `differential-review` (Trail of Bits) | same repo/commit, path `plugins/differential-review/skills/differential-review`; vendored with one marked local section (see ORIGIN.md); CC-BY-SA-4.0 | Security-focused review of diffs: blast radius, test coverage of changed code, regression of earlier fixes | Every change to riskgate/execution needs a security-minded diff review (CI-05) | [SRC] markdown only; `allowed-tools` lists Read/Write/Grep/Glob/Bash (uses git blame) — acceptable in dev |
| superpowers (obra) | Already enabled at user level, v7.0.2 @ `22f0b463e7a5e579904dd6211a520321035526f7` (also the commit pinned by Anthropic's official marketplace) | Process discipline: TDD, systematic debugging, verification before completion, skill-writing | Directly supports test-first development of the production plane | [SRC] installed copy verified byte-identical to upstream `22f0b463` on 2026-12-03 (only a runtime `.in_use` marker differs); single SessionStart hook reads a local file, no network. **Synced from the owner's account, not pinned by this repo** — re-verify after account-level updates. Its assertive tone must not override `CLAUDE.md` |
| Built-in `/security-review`, `/code-review` | Bundled with Claude Code | Security and correctness review of diffs | No install; complements Codex review | Bundled |

### 1.2 Planned / later

| Component | Origin / pin | Status | Condition / notes |
|---|---|---|---|
| `pr-review-toolkit` agents (Anthropic) | github.com/anthropics/claude-plugins-official @ `e599fbcef8b361848e833ec5e3f5de10f450dac7`, `plugins/pr-review-toolkit` | PLANNED (Phase 5) | Markdown-only agents [SRC]. Vendor `silent-failure-hunter` and `pr-test-analyzer` into `.claude/agents/` when the broker adapter is written — swallowed broker errors are a top risk |
| Trail of Bits `sharp-edges`, `insecure-defaults` | same ToB commit | PLANNED (Phase 11) | Markdown-only [SRC]; for the security review phase. Do not take `insecure-defaults/workflows/audit.js` |
| anthropics/claude-code-security-review (GitHub Action) | `0c6a49f1` (2026-02-11), MIT | LATER | CI security review; needs an Anthropic API key secret in CI; README states it is not hardened against prompt injection; override default model. Owner cost decision |
| Massive (ex-Polygon) MCP | github.com/massive-com/mcp_massive tag v0.10.0 @ `c58ec7e4` | LATER (research plane only, paid key) | [SRC] Built-in Greeks are European BS with q = 0 — never treat as ground truth. Builds tool index from remote `llms.txt` at startup. Data-only key |
| ORATS CLI/MCP | npm `@orats/cli` | LATER (tied to OI-3) | [DESC] only; its installer writes agent config — wire by hand after source review |
| Alpaca MCP (data toolsets only) | github.com/alpacahq/alpaca-mcp-server v2.4.1 @ `63cc4278` | LATER | Only with a throwaway paper account and `ALPACA_TOOLSETS` excluding trading; key still authorises paper orders via REST |
| Trail of Bits `supply-chain-risk-auditor` | same ToB commit | LATER | Calls several external APIs and `gh auth token`; pip-audit already covers the core need |

### 1.3 Rejected

| Component | Reason |
|---|---|
| Direct connection of any brokerage MCP to an AI agent (Tradier, IBKR, Alpaca trading toolsets, community robin_stocks wrappers, or Robinhood without the guard) | Order placement without the deterministic risk gate. **Robinhood Agentic Trading MCP is ADOPTED via the MoneyTree guard (ADR-003):** agents connect to the guard, and the guard holds the token |
| Community Robinhood MCPs (robin_stocks-based) | Unofficial API, ask for account password; violates BR-01 |
| anthropics/financial-services plugins | Investment-banking/PE workflows on paid enterprise data feeds; option-vol skill is untested prose delegating maths to LSEG |
| tradermonty/claude-trading-skills | Discretionary equity focus; partly machine-generated by unattended pipelines; fetches unpinned remote CSVs; European-only pricing |
| K-Dense-AI scientific skills bundle | Mostly unrelated domains; generic stats skills add nothing over our own |
| Financial Datasets MCP | Stale (last commit 2025-06), equities/fundamentals only |
| Community FMP / Databento MCPs | Not vendor-published; large unaudited tool surfaces |
| ToB `gh-cli`, `modern-python` | SessionStart hooks install PATH shims and intercept tools |
| `security-guidance` plugin | Hook pip-installs an unpinned package at session start; LLM call on every stop |
| Pay-per-call "trading signal" MCPs from the registry | Wallet payments, opaque hosted logic, unverifiable |
| ValuEdge Stock Screener connector (appeared in the owner's account during this session) | Not reviewed; equity-fundamentals screener with no options data; not needed. Not to be used for MoneyTree work unless reviewed and added here |

## 1.6 Owner-requested trading skill repositories — review 2026-12-03 (ADR-016)

Cloned shallow at the pinned commits into an isolated scratch directory, read in full by two independent
reviewers, never executed. Hidden/bidi Unicode scan clean in all four. Decision: **none vendored**; ideas
adapted into `compounding-research` and MoneyTree code, with attribution.

| Repository @ commit (date) | Licence | What it is | Blocking findings | Adapted (idea, not code) |
|---|---|---|---|---|
| jakeschincariol/trader-skill @ `5189e79b9a480755a3733ac9713f5353981dbe18` (2026-10-14) | MIT | 11 skills: alerts, SEC analyst, budget, risk, broker, news, Pelosi PTRs, 13F copycat, screener, tax lots, rebalance; stdlib Python, ~175 offline tests | `trader-broker` has Claude call Alpaca/IBKR order tools directly (desktop config holds API keys); the "yes" check is passed by the AI itself; rebalance ignores T+1; copy-trading signals without evidence | Min-of-limits sizing in integer cents; tax-lot / wash-sale logic (for the future P&L ledger); SEC `first_filed` for point-in-time fundamentals |
| jakeschincariol/day-trader-skill @ `3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd` (2026-10-20) | MIT | v2 of the above plus scanner, ORB entry, exits, time machine; ~290 tests | Same broker design; day-trading defaults (USD 5k, PDT); no settled-cash or cost model; folklore setups | Break-even 1/(1+R); stop-first intrabar ordering (used in E1); strictly-prior-sessions resampling; completed-bar discipline (strategies.swing); risk-check catalogue with "exits never blocked" and verdict fingerprinting |
| zubair-trabzada/ai-trading-claude @ `c6d7252211a72405cefaff3e62d27a032c58348c` (2026-04-07) | MIT | 16 prompt-template skills + 5 agents; one PDF script | All numbers come from WebSearch (prompt-injection surface); LLM "Trade Score"/"Strong Buy" presented as quantitative; `curl \| bash` global installer that overwrites same-named skills; no tests; wrong POP formula (credit/width); no `allowed-tools` | Nothing |
| staskh/trading_skills @ `34471056c18ab74784d805d9a26220287c451d64` (2026-11-30) | MIT | 32 skills over a Python package + MCP server (yfinance, Nasdaq, ForexFactory, IBKR, Massive); 60 test files | IBKR MCP exposes `placeOrder` behind an AI-settable `execute` flag; correlation on price levels (bug); earnings lookup fails open; unpinned uvx/pip installs; spoofed UA scraping | Fail-closed event calendar design (FOMC table + cross-checked economic calendar), inverted to fail closed; BSM-with-q Greeks as a cross-check reference; provenance fields on reports |

## 1.5 Connector and plugin review — 2026-12-03 (session 3)

The owner's account now exposes many claude.ai connectors and plugins. Each was assessed for MoneyTree.
Nothing here enters the production plane (the planner and guard use only the standard library).

| Component | Decision | Use / reason |
|---|---|---|
| **Robinhood Agentic Trading** (claude.ai custom connector, `agent.robinhood.com/mcp/trading`) | **ADOPTED** behind the guard (ADR-003/013/014) | Desk data and orders. Added by the owner (`docs/owner/connect-robinhood.md`). Tool schemas to be pinned at first connection |
| TradingCalc MCP (plugin `tradingcalc`, release 2.17.0) | **ADOPTED, development only** | Independent cross-check for our Black-Scholes/IV code. Signed outputs captured as golden fixtures (`tests/golden/tradingcalc_bs.json`). Never called at run time. Its order-like tool names (`pre_trade_check`, `carry_trade`) are blocked by the guard's non-Robinhood rule, which is harmless |
| Scheduled tasks + push notifications (Claude Code cloud) | **ADOPTED** | Desk schedule and management-by-exception alerts (OX-03/04/06) without a PC or paid hosting |
| Gmail / Google Calendar connectors | LATER | Optional email copy of the daily summary. Push covers OX-04. Adopt only if the owner wants email |
| fiscal-ai, financialfilings, FactSet, S&P, MSCI, Daloopa (plugins) | LATER (research plane) | Fundamentals and earnings dates would let the planner skip expirations spanning earnings. They need owner sign-in and some need paid entitlements. Escalate before use |
| ValuEdge Stock Screener | REJECTED (unchanged) | Equity fundamentals only, no options data; the desk screens on options liquidity |
| tradeos, pyvar-portfolio-analytics, morningstar, vanguard-advisor-tools | REJECTED | Discretionary TA / fund / advisor tooling; not deterministic or not relevant to a single-account options desk |
| equity-research, investment-banking, private-equity, model-builder, earnings-reviewer, market-researcher | REJECTED for the desk | Analyst-report workflows on paid feeds. The earnings calendar need is covered by the LATER row above |
| Legal, Etsy, SEO, marketing, small-business, design, brand-voice plugins and connectors | REJECTED | Unrelated. They widen the tool surface of every session. Owner action OA-2: disable them for MoneyTree |
| `dataviz`, `frontend-design` skills | LATER (Phase 5 command center) | Dashboard charts |

**Skills worth acquiring (recommendation, no cost):** none new for now. The gap is data, not skills: an
earnings-calendar source for the planner (see the LATER row). Re-assess when the command center (Phase 5) starts.

### 1.4 Environment hardening (in `.claude/settings.json`)
- `enableAllProjectMcpServers: false` — every MCP server must be approved individually.
- Deny rules for secrets files, production limits, approved strategy registry, the settings file itself, live-mode flags, and MCP tools whose names suggest orders, cancels, exercise or money movement. These are a convenience layer, not the security boundary: the boundary is that **no live credential exists anywhere an AI runs** (SR-01).
- Rule syntax verified against Claude Code docs (2026-12-03): MCP wildcard deny patterns, `Bash(*--live*)` and `enableAllProjectMcpServers` are valid. Known weakness: `./`-prefixed path rules resolve against the session's working directory; `/`-prefixed rules anchor to the project root and are more robust. **Owner action (OA-1):** change the `./` prefixes to `/` in `.claude/settings.json` — the file denies AI edits to itself, so the AI does not make this change.
- Recommendation to owner: disable unrelated user-level plugins/connectors (accounting, commerce, email write tools) in MoneyTree development sessions to reduce prompt-injection and exfiltration surface.

---

## 2. Python libraries

Target Python 3.13 (constraints: ruptures, hmmlearn, optopsy require < 3.14). Versions verified on PyPI 2026-12-03. Pins are recorded in `pyproject.toml`/`uv.lock` at the phase each library is first used.

### 2.1 Development tooling (ADOPTED, pinned in `pyproject.toml`)
pytest 9.2.0 · hypothesis 6.170.27 · ruff 0.17.6 · mypy 2.4.1 · import-linter 2.17 · pip-audit 2.10.1 · bandit 1.9.4 · hatchling 1.33.0 (build).

### 2.2 Planned runtime stack

| Package | Version | License | Role | Rationale / caveats |
|---|---|---|---|---|
| numpy | 2.5.x (fallback 2.4.x if numba incompatible) | BSD | numerics | verify numba compatibility at adoption |
| scipy | 1.18.1 | BSD | root finding, stats | |
| pandas | 3.1.2 | BSD | interop with stats libs | pandas 3 copy-on-write semantics |
| polars | 2.2.0 | MIT | chain processing | primary dataframe |
| pyarrow | 26.0.1 | Apache-2.0 | Parquet | |
| duckdb | 2.0.1 | MIT | SQL over Parquet data lake | |
| pydantic | 2.14.4 | MIT | config/spec validation | strategy specs, limits file |
| exchange_calendars | 4.13.4 | Apache-2.0 | NYSE sessions, early closes | verify Cboe index-option 16:15 calendar handling (or `pandas_market_calendars` 5.7.0) |
| **QuantLib** | 1.44 | BSD-3 | **reference** American pricing (FD, BAW, Bjerksund–Stensland), dividend handling | test-only reference; industry standard |
| **vollib** | 1.0.11 | MIT | **reference** European BS/Black-76 and Jäckel "Let's Be Rational" IV | test-only reference; `py_vollib` is now a deprecated alias |
| statsmodels | 0.15.0 | BSD-3 | regression, Markov-switching regimes | preferred over hmmlearn (limited maintenance) |
| arch | 9.0.0 | NCSA | GARCH, bootstrap, SPA/Reality Check | |
| scikit-learn | 1.9.1 | BSD-3 | mixtures, time-series splits | |
| skfolio | 1.15.10 | BSD-3 | `CombinatorialPurgedCV` | best maintained CPCV implementation |
| empyrical-reloaded | 0.7.3 | Apache-2.0 | performance metric source of truth | cross-checked by golden tests |
| cvxpy | 1.9.4 | Apache-2.0 | constrained sizing (if needed) | optional |
| ruptures | 1.1.10 | BSD-2 | offline change-point detection | research only |
| fastapi / uvicorn / htmx (versions at Phase 5) | — | MIT/BSD | command center | chosen in ADR-007 |

**Build in-house (with tests against published worked examples):** vectorised Black-Scholes-Merton / Black-76, CRR binomial / BAW American pricer, IV solver, Greeks — cross-validated against QuantLib/vollib (VALIDATION_PLAN §4); deflated Sharpe, probabilistic Sharpe, MinTRL and PBO via CSCV (~150 lines; checked against Bailey & López de Prado worked numbers and R `pbo`); the options backtester (ADR-005).

### 2.3 Rejected libraries
mibian (dead, GPL) · optlib (cannot install on 3.13) · financepy (GPL, conflicting pins) · py_vollib (deprecated alias) · backtrader (unmaintained since 2023, no options) · Backtesting.py (AGPL, single instrument) · bt / zipline-reloaded / open-source vectorbt (no options mechanics; vectorbt carries Commons Clause) · optopsy as engine (AGPL, EOD only, assignment not modelled — may be used privately as an independent sanity check) · mlfinlab (commercial licence) · mlfinpy (stale) · hmmlearn as core (limited-maintenance mode) · quantstats as metric source (0.0.x, history of metric inconsistencies; HTML reports only, if at all) · NautilusTrader / LEAN as the core engine (see ADR-005; re-evaluate NautilusTrader after 2.0 is stable).

---

## 3. Brokerage and market-data integrations

See `DECISION_LOG.md` ADR-003 (broker) and ADR-004 (data). Summary of candidates and evidence lives in `docs/research/` once each integration phase starts.

## 4. Historical options data (owner cost decision OI-3)

| Vendor | Coverage | Granularity | Greeks/IV | Price (individual, verified 2026-12-03 on vendor sites unless marked) | Verdict |
|---|---|---|---|---|---|
| **ThetaData Options Standard** | 2016→ | tick NBBO + trades (resample to 1-min/EOD) | IV + 1st-order Greeks | USD 80/mo (USD 64/mo annual); index add-on extra [price unverified] | **Recommended primary** |
| ThetaData Pro (one month) | 2012→ | tick | 2nd/3rd order | USD 160/mo | Optional one-off backfill 2012–2015 (confirm local-archive rights) |
| ORATS Delayed | 2007→ EOD/near-EOD; delisted names | near-EOD, 1-min from 2020 | smoothed IV/Greeks | USD 199/mo | Recommended for 1–2 months as an independent cross-check and 2008 coverage |
| historicaloptiondata.com | 2002→ | EOD | some | one-off USD 575–1,905 | Alternative to ORATS for long history; check samples |
| Massive (ex-Polygon) | 2–5+ yrs | NBBO only on USD 199 tier | snapshots | USD 0–199/mo | Rejected as primary |
| Databento OPRA | 2013→ | tick/1s/1m | none | pay-per-byte; USD 199/mo live | Upgrade path for live data |
| Alpaca | 2024-02→ | bars/quotes | snapshots | USD 99/mo for OPRA | Too short for backtesting |
| Cboe DataShop / Livevol | 2004→ | EOD with 15:45 snapshot | optional | not published (expected thousands) | Gold standard; only if needed later |

**Estimated steady-state data cost: USD 80–130/month, plus about USD 400 one-off backfill.** Pending owner approval.

---

## 5. Change procedure for this inventory
1. Candidate identified → read source in an isolated directory (never execute) → record evidence here.
2. For skills: RED/GREEN test per `superpowers:writing-skills` before adoption.
3. Pin by commit SHA (skills) or exact version + lockfile hash (libraries).
4. Re-review on every version bump; `pip-audit` in CI catches known vulnerabilities between reviews.

## 6. Verification log

| Date | Check | Result |
|---|---|---|
| 2026-12-03 | Vendored ToB skills vs upstream `149d7b21` (recursive diff) | Byte-identical except the marked local section appended to `differential-review/SKILL.md`; LICENSE identical |
| 2026-12-03 | Full read of both vendored SKILL.md files; scan of all skill files for scripts, exec bits, URLs, HTML comments, hidden/bidi Unicode, agent-directed exfiltration phrasing | Clean. Found and fixed: `differential-review` delegated to an uninstalled agent and two uninstalled skills |
| 2026-12-03 | Installed superpowers vs upstream `22f0b463` | Identical |
| 2026-12-03 | All four project skills discovered by Claude Code | Yes (listed in session skill registry) |
| 2026-12-03 | Custom skills re-read for loopholes | Fixed: "bug fix" loophole in `guardrail-change-control` (added test-for-loosening); spread sizing wording in `options-backtest-integrity` limited to defined-risk mode |
| 2026-12-03 | Settings permission syntax | Valid; path-anchor weakness recorded as owner action OA-1 |
| 2026-12-03 | Four owner-requested trading skill repos (§1.6) read at pinned commits; scripts, hosts, credentials, hidden Unicode, order paths | None vendored (ADR-016): 3 of 4 give an AI order tools; 1 is web-search scoring. Ideas adapted with attribution |
| 2026-12-03 | `compounding-research` RED/GREEN with subagents | RED gaps closed in GREEN; REFACTOR added rule 9 |
| 2026-12-03 | TradingCalc 2.17.0 `kelly_frontier` golden values (α = 0.8: λ = 0.5 → 0.512; P = 0.05 → λ = 0.13864688) | Matched by `growth.prob_ever_below` / `kelly_fraction_for_ruin` to 1e-12 |

