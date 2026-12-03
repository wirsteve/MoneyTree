# Strategy Selection Framework — compounding-first

| Field | Value |
|---|---|
| Status | v1.0 — 2026-12-03 (ADR-015; REQUIREMENTS CG-01 – CG-10) |
| Decides | Which strategy versions are proposed to the owner, at what size, at the current capital |
| Executed by | `moneytree.validation` (deterministic). The owner approves; AI never approves |

## 1. Objective
Maximise the **median compounded account value** over a three-year horizon, net of all costs, subject to:
- P(equity ever ≤ 80% of starting capital within three years) ≤ 5% (G16)
- 95th-percentile drawdown ≤ 10% (G8)
- executable at the current equity, with no new deposit (G18)
- every guardrail (GR-*) and hard ceiling (GR-11)

"No strategy" is a valid selection. Capital sits in cash (later: a T-bill instrument, once one is
validated) until a candidate qualifies.

## 2. Pipeline
```
hypothesis (literature / discovery scan / owner idea)
  → pre-registration (rules, trials, gates, selection rule)         strategies/registry/candidates/
  → dev + validation run with execution realism (CG-03)            moneytree.validation
  → eligibility gates G1–G18                                       VALIDATION_PLAN §6.3
  → derived sizing: largest k ∈ {1, .75, .5, .33, .25} passing G8 + G16
  → rank eligible by median 3-year wealth at k (ties: lower P(halt), then fewer trades)
  → lockbox once for the top candidate
  → evidence report → owner approval of exact version + size + limits hash
  → R1 shadow (10 days, no orders) → R2 minimum size → R3 ramp
  → live monitoring vs expectation bands; automatic suspension (VALIDATION_PLAN §9)
```

## 3. Scorecard shown to the owner (one per candidate)
| Item | Why |
|---|---|
| Median, 5th and 95th percentile account value in 3 years from today's equity, at the proposed size | The objective, with its spread |
| P(halt), P(equity ≤ 50%) | Probability of exhausting the account (CG-07) |
| Proposed fraction of equity per position (k) and the dollar amount today | Account vs position (CG-02) |
| Win rate [Wilson 95% CI] vs break-even win rate | Whether the win rate is an edge (CG-04) |
| Expectancy per trade after costs; average win and loss; worst trade | Position level |
| Trades per year, holding days, time invested, annual cost drag | Frequency (CG-06) |
| Deflated Sharpe and trial count | Multiple-testing honesty (G4) |
| Stress periods; lockbox result | Out-of-sample and tail behaviour |
| Capital tier and what changes at the next tier | CG-08 |

## 4. Capital tiers (CG-08)
The strategy set follows equity. Crossing a tier makes that tier's families **eligible for research**; it
never switches anything on by itself. Thresholds come from the instruments' minimum economic size and
are revised with evidence.

| Tier | Equity | Feasible families | Not feasible because |
|---|---|---|---|
| T0 | USD 0–1,000 (now: USD 150) | Fractional-share ETF rules: trend/allocation (C), short-horizon reversal (M), calendar (M4); cash or T-bill when idle | One SPY/QQQ option contract costs ~USD 500–1,500+; a 5%-of-equity loss cap is USD 7.50 at USD 150; CSP collateral = strike × 100 |
| T1 | USD 1,000–5,000 | T0 + long options on low-priced liquid ETFs where premium ≤ GR-11 cap (rarely useful: no validated edge so far) | CSPs on liquid ETFs still need ~USD 5,000+ |
| T2 | USD 5,000–25,000 | T1 + cash-secured puts on liquid ETFs priced USD 20–50 (desk planner exists, ADR-014) | — |
| T3 | ≥ USD 25,000 or margin approval (ADR-003 option B) | Defined-risk spreads on European index options (owner decision) | Needs a margin-approved account; charter amendment |

At about 2.4% a year (M1-type growth), going from T0 to T1 by compounding alone would take decades. The
tiers exist so that nothing has to be rebuilt as the account grows, not because growth to them is expected
soon.

## 5. Allocation among several qualified strategies
If more than one strategy qualifies, combine them only as a **pre-registered portfolio** (for example a
monthly core plus a short-horizon overlay using idle cash). Validate the combination as one variant, and
size the total, not each part, by G8/G16. The settled-cash ledger is shared, so overlays can't use
unsettled proceeds.

## 6. Re-selection and retirement
- Monthly: live results vs expectation bands. Breaches suspend (VALIDATION_PLAN §9).
- Quarterly, or when equity crosses a tier: re-run discovery and the current pre-registered study (new
  version, new trials), and re-derive the size from current equity.
- A retired strategy's evidence stays in `evidence/`. Reviving it is a new version.

## 7. What never counts as a reason to select
Win rate alone · best backtest CAGR · best cell of a parameter grid · an AI's rating or narrative · a
popular strategy's reputation · a third party's backtest that we can't reproduce · the wish to reach a
round-number target faster.
