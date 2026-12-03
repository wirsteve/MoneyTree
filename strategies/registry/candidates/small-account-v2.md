# Pre-registration: small-account study v2, compounding-first (starting capital USD 150)

Registered 2026-12-03, **before any backtest on real data was run** (VALIDATION_PLAN §6.1). Study v1
(`small-account-v1.md`) was registered but never run; v2 supersedes it. To stay conservative, v1's seven
variants still count as trials. Changes after this commit create v3 and add trials.

## What changed from v1, and why
In this session the owner set the objective (ADR-015): maximise **sustainable compounded account growth**
through consistent, modest, high-probability gains, with a low probability of exhausting the account.
v2 therefore:
1. adds short-horizon, high-win-rate ETF candidates from the literature (M1–M4);
2. selects on **median compounded account growth at a ruin-constrained size**, not on Sharpe;
3. adds gates for the probability of hitting the halt (G16), growth over cash (G17) and
   executability at the current capital (G18).

## Question
Which rules, if any, give credibly positive expectancy **after costs**, can be executed with USD 150 in a
Robinhood cash account (fractional ETF shares, USD 1 minimum dollar order, buys only from settled cash at
T+1), and give the highest median compounded growth while keeping P(hitting the 20% halt within three
years) ≤ 5%?

## Variants (trial count N = 11, benchmark excluded)
| ID | Family | Rule (fixed from the cited source, not tuned) |
|---|---|---|
| B0 | benchmark | SPY buy and hold (not a candidate) |
| C1–C5 | monthly trend/momentum | as `small-account-v1.md` |
| O1, O2 | long SPY options | as `small-account-v1.md` (control; not executable at USD 150) |
| M1 | RSI(2) pullback, SPY | close > 200-day SMA and Wilder RSI(2) < 10 → buy; sell when close > 5-day SMA; 10-day time stop (Connors & Alvarez 2009) |
| M2 | RSI(2) pullback, index ETFs | as M1 over SPY QQQ IWM MDY DIA EFA EEM, one position at a time, most oversold first |
| M3 | Internal bar strength | IBS = (C−L)/(H−L) < 0.2 and close > 200-day SMA → buy; sell when IBS > 0.8; 5-day time stop; SPY, QQQ (Pagonidis 2013) |
| M4 | Turn of the month | SPY from the open of the month's last trading day to the open of the 4th trading day of the next month (Lakonishok & Smidt 1988; McConnell & Xu 2008) |

Code: `src/moneytree/strategies/swing.py` (M1–M4), `src/moneytree/strategies/allocation.py` (C1–C5),
`src/moneytree/backtest/long_options.py` (O1–O2).

## Data
Yahoo Finance daily OHLC with adjusted close, fetched 2026-12-03 for the v1 universe plus DIA. SHA-256 of
every file goes in the evidence manifest. Indicators may use history before 2005. Cash earns 0%.
Survivorship: today's ETFs only (disclosed).

## Execution model
- **M family** (`moneytree.backtest.swing`): signals on the close of day t; fills at the t+1 open with
  slippage; one position at a time; buys only from settled cash (sale proceeds settle T+1), so no
  good-faith violations; USD 1 minimum order; fractional shares.
- **C family**: as v1 (`moneytree.backtest.allocation`).
- Slippage 5 bps per side (G3 stress: 10 bps). Commission USD 0. SEC/TAF fees on sells are below a cent at
  this size and are ignored (disclosed).
- **Sensitivity only, never used for selection:** M family with fills at the signal close (an order sent
  just before the close).

## Partitions
Development 2005-01-01 to 2018-12-31 · validation 2019-01-01 to 2024-12-31 · walk-forward windows =
calendar years 2006–2024 · **lockbox 2025-01-01 to 2026-11-30, evaluated once, for the selected variant
only**.

## Gates on development + validation (fail any → not eligible)
| Gate | Rule |
|---|---|
| G1 | ≥ 100 trades (C family: holding-changing rebalances) |
| G2 | Positive net return in the development period **and** in the validation period, at full size |
| G3 | Net return over dev+val still positive at 10 bps slippage |
| G4 | Deflated Sharpe ≥ 0.95 on daily returns, N = 11, trial Sharpes of all variants run |
| G7 | Positive return in ≥ 60% of calendar years 2006–2024 |
| G8 | 95th-percentile block-bootstrap max drawdown ≤ 10% at the chosen exposure |
| G13 | Liquidity: universe limited to the most liquid US ETFs (by construction; checked again live) |
| **G16** | Block-bootstrap P(equity ever ≤ 80% of start within 756 trading days) ≤ 5% at the chosen exposure |
| **G17** | Median 3-year compounded wealth at the chosen exposure > starting capital (beats cash at 0%) |
| **G18** | Executable at USD 150: fractional ETF shares, USD 1 minimum, settled-cash funding (O1/O2 fail) |

Block bootstrap: circular, 21-day blocks, 2,000 paths, seed 20261203.

## Sizing (derived, not a trial)
Exposure k = the largest value in {1.0, 0.75, 0.5, 0.33, 0.25} for which G8 and G16 both pass. The rest
stays in cash. Account return = k × strategy return (CG-02).

## Selection (compounding-first, fixed in advance)
1. Eligible = passes G1–G4, G7, G13, G16–G18 at some k.
2. Pick the eligible variant with the **highest median 3-year compounded wealth** at its k. Ties go to the
   lower P(halt), then to fewer trades.
3. Evaluate the lockbox once, at k. Pass criteria: net return > 0 and max drawdown ≤ 10%. If the lockbox
   holds fewer than 30 trades, the outcome is "insufficient lockbox evidence". The variant may then go
   only to R1 shadow mode (no orders) to gather out-of-sample evidence.
4. If nothing is eligible, or the lockbox fails: **"no strategy qualifies: preserve capital"**.

## Reported for every variant (not gates)
Win rate with a Wilson 95% interval; average win and loss; break-even win rate p* = (L + c)/(W + L);
expectancy per trade; trades per year; average holding days; time invested; empirical Kelly fraction on
trade returns; cost drag per year; stress periods (2008, Feb 2018, Q4 2018, Mar 2020, 2022);
position-level versus account-level returns.

## Exploratory study E1 (descriptive only, development data, not selectable)
On SPY 2005–2018: profit target ∈ {0.5, 1, 2, 3, 5}% × stop ∈ {0.5, 1, 2, 3, 5}% or none × time stop ∈
{5, 10, 20} days.
- Entries: every day at the open (unconditional), and on M1 signal days (conditional).
- Exits: within each daily bar the stop is checked before the target (conservative). Gaps fill at the open.
- Cost: 10 bps round trip.

Purpose: measure how targets and stops trade win rate against expectancy and growth per year. It informs
methodology only and is never used to pick parameters for this study.

Any selected rule still needs: an owner-approved scope change (ETF share purchases are outside the desk
guard today), then R1 shadow → R2 → R3 (VALIDATION_PLAN §8). Live trading stays disabled.
