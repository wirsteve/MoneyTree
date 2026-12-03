---
name: options-backtest-integrity
description: Use when designing, coding, running, reviewing or reporting any MoneyTree options backtest, strategy result, parameter sweep or "is this strategy profitable" question — especially when someone wants numbers fast, has already tried many parameter combinations, or wants to go live based on backtest results.
---

# Options backtest integrity

## Core principle
A backtest is evidence only if it simulates **what production would actually do** — the same exit rules, the same risk gate, realistic fills — on data the strategy was not tuned on. Generic good practice (costs, no mid fills, out-of-sample) is necessary but not sufficient; the MoneyTree-specific rules below are where backtests usually go wrong.

## Mandatory checklist
| # | Rule | Why / how |
|---|---|---|
| 1 | **Apply production exit rules, never hold to expiration.** | GR-07: positions close before the expiration cut-off; short calls exit before ex-div when extrinsic < dividend. A hold-to-expiry backtest tests a strategy production can't run. |
| 2 | **Route every simulated order through `riskgate`.** | Same code as production (VALIDATION_PLAN G14). Report rejections; never exempt the backtest. |
| 3 | **No same-bar look-ahead.** | With EOD data, a signal computed from day *t* close cannot fill at the *t* close mid. Fill at *t+1* (open/near-open quote if available, else *t+1* close) or at the *t* close **natural** price with a documented justification. Intraday profit targets cannot be assumed hit from EOD data. |
| 4 | **Fill model**: default mid + 50% of half-spread adverse per leg, combo filled as one order; stress at natural (2× slippage) — gate G3. | Mid fills inflate premium-selling results the most. |
| 5 | **Costs**: per-contract commission, exchange/ORF/OCC/SEC/FINRA TAF fees, open and close. | |
| 6 | **Size by max loss, then check cash.** Contracts = floor(per-position max-loss limit (GR-10, % of equity) ÷ max loss per contract); then verify collateral (cash-secured put: strike × 100; spreads, defined-risk mode only: width × 100) fits settled funds (T+1). Only GR-06 structures allowed in the configured account mode — in cash mode, spreads are not tradable at all. | Available collateral is a ceiling, not a sizing rule; sizing to it puts most of the account in one trade. |
| 7 | **Count every variant tried** and record it in the strategy spec. | Needed for deflated Sharpe (G4) and PBO (G5). A best-of-N result re-run on the same data confirms nothing. |
| 8 | **Lockbox holdout is evaluated once per version, by `moneytree.validation`** — never by the strategy's author during development. | VALIDATION_PLAN §6.2. |
| 9 | **Point-in-time data**: dividends, earnings, corporate actions and universe membership as known at the time. | |
| 10 | **Emit an evidence manifest** (VALIDATION_PLAN §3). | Unreproducible results don't count. |

## Reporting results
Report, in order: (1) gate table G1–G15 pass/fail/not-run; (2) net-of-cost metrics with confidence intervals, drawdown distribution, stress periods; (3) number of variants tried and deflated Sharpe; (4) known limitations of the data/fill model. **Never** state or imply that a strategy is ready for real money from a backtest alone. The path to money is: all gates pass → owner approval of the exact version → controlled release R1 shadow → R2 one-contract shakedown → R3 ramp (VALIDATION_PLAN §8). Do not substitute a generic "paper trade for N weeks" recommendation for that plan.

## Red flags
- "Hold to expiration" anywhere in a MoneyTree backtest.
- Fills at `mid` from the same EOD row that produced the signal.
- A Sharpe above ~2 for a premium-selling strategy (check fills, costs, look-ahead first).
- "Confirm" a parameter set chosen from a sweep using the same data.
- Results without a variant count, manifest or riskgate rejection count.
