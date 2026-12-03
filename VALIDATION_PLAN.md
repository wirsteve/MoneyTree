# Validation Plan

| Field | Value |
|---|---|
| Status | Draft v0.2 — G16–G18 added (ADR-015) |
| Date | 2026-12-03 |
| Scope | Software qualification (IQ/OQ/PQ), strategy validation, broker integration validation, controlled release, production monitoring |

The platform will trade real money. Validation must produce **evidence** (reproducible artefacts in `evidence/`), not assertions. Nothing reaches real money without passing every applicable gate below and the owner's explicit approval of the exact versions involved.

## 1. Validation principles

1. **Independence.** The component and person/agent that validates a strategy is not the one that built it. The validator has its own code path (`moneytree.validation`) and runs on a locked holdout the research plane never sees (§6.2).
2. **Evidence over opinion.** Each gate emits a machine-readable result plus a human summary into `evidence/<artefact>/<run-id>/` with a manifest (§3).
3. **Fail closed.** A gate that cannot run (missing data, error) counts as failed.
4. **Risk-based depth.** The risk gate, broker adapter and expiration/assignment logic receive the deepest testing; reporting the lightest.
5. **Traceability.** Every requirement in `REQUIREMENTS.md` maps to at least one test or evidence item (§10).

## 2. Qualification stages

| Stage | Question answered | When |
|---|---|---|
| **IQ** Installation qualification | Is the production environment exactly what was specified (pinned dependencies, configuration hashes, secrets present only where allowed, network allowlist, clock sync)? | Every deployment, automated |
| **OQ** Operational qualification | Does every function, guardrail and failure path behave as specified, including under injected faults? | Before first release and every release touching the production plane |
| **PQ** Performance qualification | Do the strategies perform as validated, and does the whole system run end to end in the real environment? | Strategy gates before approval; system PQ during controlled release |

## 3. Evidence manifest

Every validation or backtest run writes `manifest.json` containing: run ID, UTC timestamp, git commit SHA and dirty flag, `uv.lock` hash, strategy spec hash, limits file hash, data snapshot IDs and content hashes, random seeds, tool versions, gate results, and the SHA-256 of every output file. A run is reproducible if re-running from the manifest yields identical outputs (bit-exact for deterministic code; within stated tolerance for anything stochastic with fixed seeds).

## 4. Software testing levels (OQ)

| Level | What | Tooling | Minimum bar |
|---|---|---|---|
| Static | Lint, types, architecture contracts, security scan, dependency audit | ruff, mypy strict, import-linter, bandit, pip-audit | Zero findings (justified suppressions only) |
| Unit | Every module | pytest | ≥ 90% line coverage overall; **100% branch coverage** for `riskgate`, order idempotency, expiration logic |
| Property-based | Invariants: max loss ≥ realised loss in all simulated paths; risk gate never approves a GR violation; put-call parity; Greeks match finite differences; no double submission under arbitrary retry/timeout interleavings | hypothesis | No counterexample in ≥ 10,000 cases per invariant (CI: 1,000) |
| Reference cross-check | Pricing, Greeks, IV vs reference library on a fixed grid of (S, K, T, r, q, σ), European and American | QuantLib (reference) | Price abs. error ≤ 1e-6 (European, analytic); ≤ 1e-3 (American, numeric); IV round-trip ≤ 1e-6 |
| Golden datasets | Known historical chains and trades with hand-verified P&L, fees, assignment outcomes | pytest fixtures in `tests/golden/` | Exact match |
| Integration | Data adapters, broker adapter against broker sandbox/paper or read-only mode; simulated broker for order lifecycle | pytest `-m integration` | All lifecycle paths: fill, partial fill, cancel, reject, timeout, unknown state |
| Failure injection | Stale data, crossed quotes, feed outage, broker 5xx/timeouts, duplicate callbacks, clock skew, process crash mid-order, DB unavailable, limits-file tamper, kill-switch store unreachable | Fault-injecting fakes + chaos scripts | Every case ends in the specified safe state (halt/freeze + alert); no duplicate or unintended order |
| End-to-end replay | Replay recorded market days through the full production stack against the simulated broker | Replay harness | Decisions identical to backtest engine for the same inputs (**backtest/production parity**) |
| Kill-switch drills | All three kill paths, in each mode (halt, cancel, flatten) | Scripted + manual | New orders stop ≤ 10 s; state persists across restart |
| Security | Threat-model review, secrets scanning, authN/authZ tests on command center, dependency review | gitleaks/trufflehog, manual review, Codex review | No open critical/high findings |

### 4.1 Guardrail test catalogue (mandatory, OQ)

For **each** GR requirement there is at least one positive test (compliant order passes) and one negative test per violation mode (order rejected with the correct reason code). Examples: second account ID → halt (GR-01); any money-movement endpoint string in source → build fails (GR-02); margin-enabled account fixture → halt (GR-03); order needing $1 more than settled cash after reserves → reject (GR-04); naked short call/put, ratio spread, legging attempt → reject (GR-06, GR-09); position open at cut-off → forced exit generated (GR-07); short call before ex-dividend with extrinsic < dividend → exit (GR-07); config value above hard ceiling → refuse to start (GR-11); market order, extended hours, price outside band → reject (GR-12); repeated intent / timeout-then-retry → single order (GR-13); 11-second-old quote → reject (GR-15).

## 5. Data validation

- Ingest checks: schema, ranges, bid ≤ ask, monotonic timestamps, duplicate rows, missing strikes/expiries, put-call parity outliers, IV outliers, splits/corporate actions applied.
- Cross-source reconciliation on a sample (e.g. vendor EOD vs broker chain snapshot) with tolerance thresholds.
- Point-in-time checks: no field used at time *t* has a source timestamp > *t*.
- Data quality report per snapshot stored as evidence; strategies cannot be validated on a snapshot that failed checks.

## 6. Strategy validation gates (PQ — strategy level)

Run by `moneytree.validation`, independent of the strategy's author. A strategy version is **eligible for owner approval** only if every gate passes.

### 6.1 Pre-registration
Before backtesting, the hypothesis, economic rationale, universe, parameters and parameter search space are recorded in the strategy spec. The number of variants tried is logged (needed for the deflated Sharpe ratio). Post-hoc changes create a new version and count as additional trials.

### 6.2 Data partitioning
- **Development set**: oldest data; free use by research.
- **Validation set**: walk-forward, rolling or anchored; used for model selection.
- **Lockbox holdout**: the most recent 18–24 months (exact window fixed in `DECISION_LOG.md` once the data vendor is chosen), stored with access logging; evaluated **once** per strategy version by the validator. Research agents have no read access.

### 6.3 Gates

| # | Gate | Default threshold (owner may tighten) |
|---|---|---|
| G1 | Sample size | ≥ 100 independent trades in development+validation, ≥ 30 in lockbox; otherwise "insufficient evidence" |
| G2 | Net-of-cost performance | Positive expectancy after commissions, fees and the default fill model in validation **and** lockbox |
| G3 | Cost stress | Still positive expectancy with 2× modeled slippage, and breakeven slippage reported |
| G4 | Deflated Sharpe ratio | Probability true Sharpe > 0 after accounting for number of trials, skew, kurtosis ≥ 0.95 |
| G5 | Probability of backtest overfitting (CSCV) | PBO ≤ 0.20 |
| G6 | Parameter stability | Performance in a ±20% neighbourhood of chosen parameters retains ≥ 50% of the Sharpe; no isolated peaks |
| G7 | Walk-forward consistency | Positive net result in ≥ 60% of walk-forward windows |
| G8 | Drawdown | Bootstrapped (block bootstrap) 95th-percentile max drawdown at proposed sizing ≤ 50% of the owner's max-drawdown limit |
| G9 | Stress periods | Results reported separately for Feb 2018, Q4 2018, Mar 2020, 2022; no single stress period loss exceeds the daily/weekly limits' design assumptions at proposed sizing |
| G10 | Tail and gap risk | Worst historical overnight/weekend gap applied to every open position stays within GR limits |
| G11 | Benchmark | Risk-adjusted return compared with buy-and-hold of the benchmark and with cash; reported with confidence intervals (no threshold — informational for the owner) |
| G12 | Regime declaration | Performance by regime; strategy declares in which regimes it may open positions |
| G13 | Liquidity/capacity | All simulated fills satisfy GR-10 liquidity minimums at proposed size |
| G14 | Guardrail compliance | Zero backtest trades that the production risk gate would have rejected (same `riskgate` code runs in the backtest) |
| G15 | Reproducibility | Independent re-run from manifest reproduces results |
| **G16** | Ruin probability (CG-05, CG-07) | Block-bootstrap P(equity ever ≤ 80% of start within 3 years) ≤ 5% at the proposed size |
| **G17** | Compounded growth (CG-01) | Median 3-year compounded account value at the proposed size > starting capital (beats cash) |
| **G18** | Executable at current capital (CG-08) | Strategy can be traded at today's equity with the broker's minimum order, fractional-share rules and settled-cash funding, without a deposit |

**Sizing and selection (ADR-015).** Position size is derived, not tuned: the largest exposure that passes G8
and G16. Among eligible strategies, selection maximises median compounded account value at that size
(`docs/STRATEGY_SELECTION.md`). Win rates are always reported with Wilson intervals next to the break-even
win rate (CG-04).

### 6.4 Output
`evidence/strategies/<strategy>/<version>/validation_report.md` + `results.json`, with expectation bands for live monitoring (§9): expected return distribution, expected drawdown distribution, expected trade frequency, expected slippage. Reports state position-level and account-level returns separately and include P(halt), P(equity ≤ 50%) and the 5th/50th/95th percentile account value over three years (CG-02, CG-07). First example: `evidence/strategies/small-account-v2/20261203T153732Z/report.md`.

## 7. Broker integration validation

1. **Documentation conformance**: adapter behaviour mapped to every documented endpoint used; terms-of-use review recorded.
2. **Read-only qualification**: with the owner present, connect read-only (or with trading disabled) to the funded account; verify balances, settled cash, positions, account type, option chains against the broker app for ≥ 5 trading days.
3. **Sandbox/paper lifecycle**: if the broker offers a sandbox, run the full order lifecycle matrix (§4). If not, the simulated broker plus step 4 covers it, and this gap is recorded as a risk.
4. **Live shakedown** (see §8).

## 8. Controlled release (system PQ)

An extended paper-trading period is **not** required by the owner. The following short, low-risk steps are nevertheless necessary, because some failure modes (real fills, real fees, broker-side rejections, settlement timing, notifications on a real phone) cannot be validated any other way:

| Step | Duration | Real orders? | Exit criteria |
|---|---|---|---|
| R1 Shadow mode | 10 trading days | No. Full production stack runs against live data; intents are risk-checked and logged, not sent | Live decisions match replay of the same day in the backtester (parity); zero integrity halts not explained; daily summaries delivered |
| R2 Minimum-size live shakedown | Until ≥ 10 round trips or 20 trading days | Yes, 1 contract, single approved strategy, per-position max loss capped at the lower of USD 100 or 1% of equity | Every order reconciles; fees match model; slippage within 2× model; kill-switch drill performed live (halt + cancel); no guardrail defects |
| R3 Graduated ramp | 3 steps over ≥ 30 trading days | Yes, sizing at 25% → 50% → 100% of approved sizing | Live metrics within expectation bands; no open critical incidents |

Each step ends with a release report in `evidence/releases/` and owner sign-off to proceed.

## 9. Production monitoring and automatic suspension (continuous PQ)

Per strategy, the monitoring component compares live results to the validated expectation bands and **suspends** the strategy (no new entries; existing positions managed to exit) when any trigger fires:

| Trigger | Default |
|---|---|
| Live drawdown | > validated 95th-percentile drawdown at current sizing |
| Statistical degradation | Sequential test (SPRT / CUSUM on trade returns) rejects "performing as validated" at 95% confidence |
| Slippage | Rolling 20-trade average > 2× modeled |
| Guardrail rejections | > configured count of risk-gate rejections in a day (signals a logic/data defect) |
| Regime | Current regime outside the strategy's declared regimes (blocks entries, does not suspend) |
| Data/integrity | Any GR-17 condition (system-wide halt) |

Re-activation requires owner approval through the command center. Research may propose fixes; those go through §6 again.

## 10. Traceability matrix (initial)

| Requirement | Verification |
|---|---|
| GR-01 – GR-18 | §4.1 guardrail catalogue, property tests, failure injection, R1–R2 |
| SR-01 – SR-08 | IQ checks, security review (§4), secrets scanning, command-center auth tests, Codex review |
| BR-01 – BR-06 | §7 broker validation, simulated-broker contract tests |
| DR-01 – DR-05 | §5 data validation, point-in-time tests |
| FR-01 – FR-03 | Unit + reference cross-checks; regime feature tests |
| FR-04 – FR-07 | §6 gates; backtest/production parity replay |
| FR-08 – FR-12 | Integration, failure injection, replay, R1–R2 |
| FR-13 – FR-15 | Golden-dataset P&L tests; §9 monitoring tests with synthetic degradations |
| CI-01 – CI-05 | Repository controls review; release checklist; audit-log tests |
| OX-01 – OX-06 | UI tests on mobile viewport; notification delivery tests; drills |
| NFR-01 – NFR-09 | IQ, uptime monitoring during R1–R3, reproducibility re-runs (G15), CI |

The matrix is refined to test-level IDs as tests are written (`tests/TRACEABILITY.md`, generated from test markers).

## 11. Independent review

Before R2 the following are reviewed independently (OpenAI Codex using `CODEX_REVIEW_GUIDE.md`, optionally a human): architecture and threat model, risk gate and broker adapter code, pricing/Greeks/IV and P&L calculations, backtest fill/assignment model, validation statistics implementation, security configuration. Findings are logged in `DECISION_LOG.md` with severity and resolution. Release is blocked by any open critical or high finding.
