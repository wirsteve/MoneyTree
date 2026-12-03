# Research Methodology — compounding-first

| Field | Value |
|---|---|
| Status | v1.0 — 2026-12-03 (ADR-015) |
| Applies to | All strategy research, sizing and projections |
| Tools | `moneytree.validation.growth`, `moneytree.backtest.swing`, `moneytree.backtest.allocation`, `moneytree.validation.study_v2`, `moneytree.research.e1_targets`; skills `compounding-research`, `options-backtest-integrity` |

## 1. The question research answers
**Which rule, at which size, grows this account fastest over time without a meaningful chance of exhausting
it, after every real cost, at the capital we have now?** The answer can be "none yet". Research optimises
account-level compounded growth. Profit per trade, win rate and Sharpe are diagnostics only.

## 2. The mathematics we rely on

**Compounding.** Wealth after n trades = W₀ · Π(1 + f·rᵢ), where rᵢ is the position return and f the fraction
of the account committed. The long-run growth rate per trade is g(f) = E[log(1 + f·r)] ≈ f·μ − f²σ²/2.
- Variance is a direct cost: +10% then −10% leaves you down 1%.
- 25 × +2% turns USD 150 into USD 246.09, more than one +50% gain (USD 225). The point is not "2%". The
  point is that many small positive-expectancy steps with small variance compound reliably.

**Expectancy and break-even win rate.** For average win W, average loss L and round-trip cost c:
E = p·W − (1−p)·L − c, and p* = (L + c)/(W + L). For a plan with reward:risk R = W/L, p* = 1/(1+R) before
costs. A +0.5% target with a −5% stop needs a win rate above 90.9% (92.7% with 10 bps of cost).

**Win rate is a dial, not an edge (E1, SPY 2005–2018).** With identical entries, choosing a target from
0.5% to 5% and a stop from 0.5% to 5% (or none) moved the win rate from **16% to 93%**. Six of the 25
settings with a win rate above 80% lost money. Entries carry the edge: conditioning on an M1 signal
(oversold in an uptrend) raised expectancy in 87 of 90 exit settings. Tight stops (≤ 1%) gave the worst
growth: negative for every target below 2%, and at most +2.8% a year otherwise, against up to +12.9%
with no stop. Daily noise stops the trade out before the edge can play out.

**Sizing and ruin.**
- Full Kelly f* maximises g(f), but it is far too aggressive for a hard drawdown halt.
- By the growth-security frontier (MacLean, Ziemba & Blazenko 1992), the probability of ever falling to a
  fraction α of starting wealth at λ × Kelly is α^(2/λ − 1). With the halt at α = 0.8, full Kelly
  touches it with about 80% probability.
- Keeping that probability at 5% allows λ ≈ 0.14 (cross-checked against TradingCalc 2.17.0).
- Real return distributions have fat tails and estimation error, so MoneyTree sizes by **resampling**
  each strategy's own returns (block bootstrap). It picks the largest fraction with P(halt within three
  years) ≤ 5% (G16) and 95th-percentile drawdown ≤ 10% (G8).

**Frequency.** Annual growth ≈ trades per year × g(f). Trades per year is capped by how often the signal
fires and by settlement (a position recycles at most every holding period + 1 day). Cost per trade ×
frequency is a fixed drag.
- M3 lost half its return to a 5 bps per side cost.
- M1 has a strong per-trade edge but only 8 trades a year.
- At USD 150 a 0.1% round trip is 15 cents: as large as some whole edges.

## 3. Hypothesis sources (where candidates come from)
1. **Published, economically motivated anomalies**, used with their published parameters: trend (Faber
   2007; Moskowitz, Ooi & Pedersen 2012), momentum (Jegadeesh & Titman 1993; Antonacci 2014), short-term
   reversal (Connors & Alvarez 2009; Pagonidis 2013), calendar effects (Lakonishok & Smidt 1988), the
   variance risk premium (Coval & Shumway 2001; Bakshi & Kapadia 2003).
2. **Discovery scans (CG-09):** pre-declared signal families run over a liquidity-filtered universe. They
   report conditional expectancy versus the unconditional baseline. A scan's best cell is a hypothesis for
   a new pre-registration, never a result.
3. **Owner or third-party ideas** (for example the reviewed skill repositories, ADR-016): treated like any
   other hypothesis.
4. **Not accepted as evidence:** AI-generated scores, "Strong Buy" ratings, social sentiment,
   politician/13F copy signals, or any untested indicator recipe.

## 4. Experiment protocol
1. **Pre-register** in `strategies/registry/candidates/`: question, rules and their sources, universe,
   data, execution and cost model, partitions, gates, sizing rule, selection rule, trial count. Commit and
   push **before** running on real data.
2. **Build test-first** (unit tests for the engine, settlement, look-ahead and sizing).
3. **Run development + validation** with `moneytree.validation`. Every variant tried counts toward the
   deflated Sharpe trial count, across versions.
4. **Select by the pre-registered compounding rule.** Then evaluate the **lockbox once** (logged).
5. **Report** with `report.md` + `results.json` + `manifest.json` (data hashes, commit, seed). Report
   position and account levels, win rate with its Wilson interval against p*, expectancy, frequency,
   holding period, time invested, cost drag, stress periods, and P(halt) / P(ruin) with percentiles.
6. **Exploratory work** (like E1) stays on development data, is labelled descriptive, and never selects
   parameters for the study it informs.
7. **Changes after seeing results** create a new version with more trials. The lockbox stays sealed until
   a version selects a candidate.

## 5. Execution realism (CG-03)
- Fills at the first price observable after the signal (next open). Near-close fills are a labelled
  sensitivity only.
- Slippage 5 bps per side (stress 10 bps). That is 3–25× the live quoted half-spread of the universe
  (`spread-calibration-2026-12-03.md`); re-measured in R1 shadow mode.
- Buys only from settled cash: sale proceeds settle T+1. Same-day re-entry is impossible by
  construction, so good-faith violations can't occur.
- USD 1 minimum dollar order. Fractional shares for ETFs. No margin, no leverage, no shorting.
- Within one daily bar, the stop is assumed hit before the target. Gaps fill at the open.

## 6. Conventional assumptions we test rather than adopt
| Assumption | Finding so far |
|---|---|
| "High win rate = good strategy" | False by construction (E1); judge p* and the left tail |
| "Small targets compound fastest" | Only with an entry edge, enough frequency and low cost; M1 compounds slowly because it is rare |
| "Use a tight stop to limit losses" | On daily ETF data, stops ≤ 1% gave the lowest growth in E1 (at best +2.8%/yr vs +12.9% without) |
| "Buy and hold is hard to beat" | True for return (10.35%/yr), but it breaches a 20% halt; at ruin-constrained size it is not eligible |
| "Long options give small accounts leverage" | O1/O2 have no reliable edge and can't be bought at USD 150 |
| "More trades = more compounding" | Only if per-trade edge > cost; M2 turns negative at 10 bps |

## 7. Current state of evidence (2026-12-03)
- Study v2: **no strategy qualifies**. The near-misses C2 and M1 fail only G4.
- Next: v3 pre-registration (report §"What this means for the next version"): idle cash earns T-bill
  yield; more independent trades via a pre-declared universe; C2 + M1 combined; G8 horizon aligned with G16.
