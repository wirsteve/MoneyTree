# Study v2 report — compounding-first, USD 150 (run 20261203T153732Z)

Pre-registration: `strategies/registry/candidates/small-account-v2.md` (commit d20e6b3, pushed before the run).
Runner: `moneytree.validation.study_v2` at commit ccc130d. Data hashes, seed and lockfile hash: `manifest.json`.
Numbers: `results.json`.

## Outcome
**No strategy qualifies: preserve capital.** No candidate passed every gate on development + validation
(2005–2024). The lockbox (2025-01 to 2026-11) was **not opened**, so it remains available, unseen, for
a future pre-registered version.

The binding gate is **G4 (deflated Sharpe ≥ 0.95, 11 trials)**. None of the candidates' risk-adjusted
returns is distinguishable from the best of 11 lucky tries.

## Gate table (dev + val, 5 bps per side, full size)
| ID | Rule | Trades | CAGR | CAGR no costs | Max DD | DSR | Failed gates |
|---|---|---|---|---|---|---|---|
| B0 | SPY buy & hold (benchmark) | — | 10.35% | — | 55.2% | — | (not a candidate) |
| C1 | SPY 10-month trend | 29 | 7.88% | 7.96% | 26.4% | 0.85 | G1 G4 G8 G16 G17 |
| C2 | GTAA-5 trend | 133 | 4.47% | 4.57% | 14.5% | 0.76 | **G4 only** |
| C3 | Dual momentum top-1 | 95 | 6.64% | 7.14% | 69.3% | 0.40 | G1 G4 G8 G16 G17 |
| C4 | Dual momentum top-3 (12-1) | 180 | 8.94% | 9.34% | 51.2% | 0.66 | G4 G8 G16 G17 |
| C5 | Dual momentum top-3 (6-1) | 205 | 7.20% | 7.76% | 51.2% | 0.52 | G4 G8 G16 G17 |
| O1 | Long SPY calls in uptrends (proxy) | 193 | 1.16% | — | 32.0% | 0.13 | G2 G4 G7 G8 G16 G17 G18 |
| O2 | Long SPY puts in downtrends (proxy) | 46 | −1.69% | — | 46.1% | 0.00 | all but G13 |
| M1 | RSI(2) pullback, SPY | 160 | 2.44% | 3.26% | 15.0% | 0.46 | **G4 only** |
| M2 | RSI(2) pullback, 7 index ETFs | 322 | 1.51% | 3.16% | 21.7% | 0.15 | G3 G4 G8 G16 G17 |
| M3 | IBS reversion, SPY+QQQ | 539 | 3.29% | 6.11% | 18.7% | 0.42 | G4 G8 G16 G17 |
| M4 | Turn of the month, SPY | 240 | 0.77% | 1.99% | 24.6% | 0.09 | G2 G3 G4 G7 G8 G16 G17 |

## Position level vs account level (short-horizon rules)
| ID | Win rate [95% CI] | Break-even win rate | Avg win / avg loss | Expectancy per trade | Trades/yr | Avg hold | Time invested |
|---|---|---|---|---|---|---|---|
| M1 | 67.5% [59.9, 74.3] | 55.1% | +1.14% / −1.41% | +0.32% | 8.0 | 2.5 d | 11% |
| M2 | 64.0% [58.6, 69.0] | 60.0% | +1.14% / −1.71% | +0.11% | 16.1 | 2.9 d | 25% |
| M3 | 62.9% [58.7, 66.9] | 57.2% | +1.00% / −1.34% | +0.13% | 27.0 | 1.9 d | 31% |
| M4 | 55.0% [48.7, 61.2] | 52.2% | +1.45% / −1.58% | +0.08% | 12.0 | 3.0 d | 19% |

**M1 is the clearest example of the owner's target profile.** Its win rate's lower confidence bound (59.9%)
is above its break-even rate (55.1%), and it earns +0.32% per trade after costs, with ~1% typical gains.
But it trades about 8 times a year and is invested 11% of the time, so it adds only ~2.4% a year to the
account. At the ruin-constrained size (k = 0.33), its median three-year outcome is **USD 153.84** from
USD 150 (5th–95th: 146.89–160.91). Consistency without frequency doesn't compound into much.

## Sizing (G8 + G16): the cost of capital preservation
Buy and hold SPY grew 10.35% a year but fell 55% at worst; it would have hit the 20% halt in almost every
three-year window. The trend rules (C1, C4) reached higher median growth at full size (USD 190–195 over
three years). But P(halt) was 6–28%, and the 95th-percentile drawdown over the whole 20-year sample was
far above 10%. Only C2 and M1 could be sized inside both limits, at k = 0.25 and k = 0.33.

## Costs and frequency
Costs barely touch monthly rules (C2: 4.57% → 4.47%). They take half the return of the most frequent rule
(M3: 6.11% → 3.29%) and turn M2 and M4 negative at 10 bps. Frequency multiplies cost. At USD 150, a
0.1% round-trip cost is 15 cents a trade, about the same as M2's entire per-trade edge.

## Sensitivity (not used for selection): fills at the signal close
M1 2.53%, M2 2.17%, M3 3.26%, M4 0.98% CAGR. Executing near the close helps M2 and M4 a little and
changes no conclusion.

## Stress periods (full size)
M1 lost at most 4.6% in any listed stress window (Mar 2020) versus −36.8% for SPY in 2008. C2 lost at
most 6.0% (2022). The short-horizon rules are exposed only a few days at a time, which is why their
drawdowns are small.

## Limitations
- Survivorship: today's ETFs only.
- Yahoo adjusted data. Cash earns 0%: the real cash yield would add to every rule that sits in cash
  (M1 is in cash 89% of the time).
- O1/O2 are priced with a VIX-based Black-Scholes proxy and are not executable at USD 150 anyway.
- G8 is measured over the full 20-year sample while G16 uses three-year paths. That makes G8 the stricter
  sizing constraint. It is noted for the next version and is not changed here.

## What this means for the next pre-registered version (v3; adds trials)
1. **Idle cash should earn the T-bill rate** (a T-bill ETF or the broker's cash yield, modelled with the
   T+1 cost of switching). For a rule invested 11% of the time, this matters more than any tweak to the
   rule.
2. **More independent trades raise statistical power** without new parameters: the same RSI(2) rule on a
   pre-declared, liquidity-filtered universe (CG-09), with history back to 1993.
3. **Combine the two near-misses** (C2 as the core, M1 as an overlay in cash periods) as one pre-declared
   portfolio, since their returns come at different times.
4. Align G8's horizon with G16 (three-year paths), declared before running.
