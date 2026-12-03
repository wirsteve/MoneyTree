# Pre-registration: small-account study v1 (starting capital USD 150)

Registered 2026-12-03, **before any backtest was run** (VALIDATION_PLAN §6.1). Changes after this commit
create v2 and count as new trials.

## Question
Which strategies, if any, have statistically credible positive expectancy **after costs** and are
**executable at USD 150** in a Robinhood cash account (options Level 2, single-leg, fractional shares
available), within the charter's capital-preservation rule (halt at 20% drawdown of starting capital)?

## Constraints that shape feasibility (fixed, not tuned)
- Per-position max loss ≤ 5% of equity (GR-11 ceiling). At USD 150 that is USD 7.50.
- Halt at 20% drawdown, so gate G8 requires the 95th-percentile bootstrapped max drawdown ≤ 10%.
- Cash account: no margin, no spreads, settled funds only (T+1). Rebalance proceeds are reused one trading
  day later.
- Options Level 2: long calls/puts and cash-secured puts. One contract = 100 shares.

## Hypotheses and economic rationale
- **H1, time-series trend** (Faber 2007; Moskowitz, Ooi & Pedersen 2012): assets above their 10-month
  average tend to keep earning their premium. Below it, holding cash cuts drawdowns.
- **H2, cross-sectional / dual momentum** (Jegadeesh & Titman 1993; Asness, Moskowitz & Pedersen 2013;
  Antonacci 2014): across a broad multi-asset ETF universe, recent 12-1 month winners outperform. An
  absolute-momentum filter avoids holding risk assets in sustained declines.
- **H3, long options** (control hypothesis, expected to fail): buying options is commonly expected to
  lose on average because implied volatility exceeds realised volatility (variance risk premium; Coval &
  Shumway 2001; Bakshi & Kapadia 2003). It is tested anyway, because long options are the only options
  structure a USD 150 cash account can hold.

## Universe (point-in-time)
30 liquid US-listed ETFs covering US size and style, international, emerging markets, Treasuries,
credit, TIPS, commodities, real estate and all SPDR sectors:
SPY QQQ IWM MDY EFA EEM VGK EWJ TLT IEF SHY LQD HYG TIP GLD SLV DBC VNQ XLB XLE XLF XLI XLK XLP XLU XLV
XLY IYR USO AGG.
An ETF is eligible on a date only if it has ≥ 273 trading days of history before that date. ETFs that were
delisted before today are absent (survivorship limitation, disclosed in the report).

## Data
Yahoo Finance daily OHLC plus adjusted close (dividends and splits) and ^VIX, fetched 2026-12-03. Content
hashes go in the evidence manifest. Cash earns 0% (conservative; Robinhood cash interest is ignored).

## Execution model (all variants)
- Signals use month-end adjusted closes. Sells fill at the next trading day's open; buys at the open one
  trading day later (T+1 settlement). No same-bar fills.
- Slippage 5 bps per side (stress: 10 bps). Commission USD 0 (Robinhood). Minimum order USD 1.
  Fractional dollar positions.
- Opens are adjusted by the day's adjclose/close ratio.

## Variants (trial count N = 7, excluding the benchmark)
| ID | Rule |
|---|---|
| B0 | Benchmark: SPY buy and hold (not a candidate) |
| C1 | SPY when SPY > its 10-month SMA, else cash |
| C2 | GTAA-5: 20% each in SPY, EFA, IEF, DBC, VNQ; each slice held only when above its 10-month SMA, else cash |
| C3 | Dual momentum top-1 over the universe by 12-1 month return; held only if that return > 0, else cash |
| C4 | Dual momentum top-3, equal weight; each slot held only if its 12-1 return > 0 |
| C5 | As C4 with 6-1 month lookback |
| O1 | SPY long ~30-day ATM call, opened monthly when SPY > 10-month SMA |
| O2 | SPY long ~30-day ATM put, opened monthly when SPY < 10-month SMA |

O1/O2 pricing proxy: Black-Scholes with IV = VIX/100, r = 2%, q = 1.5%. Entry is at the next open after the
signal. Exit is the first close at +50% or −50% of premium, or after 15 trading days, filled at the
following open (GR-07: never near expiry). Fill: mid ± 50% of a half-spread equal to 0.5% of premium per
side (stress 2×). Every simulated option order is routed through `riskgate.guard.decide`.

## Data partitioning
- Development: 2005-01-01 to 2018-12-31.
- Validation: 2019-01-01 to 2024-12-31. Walk-forward windows are calendar years 2006–2024 (G7).
- **Lockbox: 2025-01-01 to 2026-11-30.** Evaluated **once**, by `moneytree.validation`, for the selected
  variant only. Access is logged in `evidence/`.

## Selection rule (fixed in advance)
1. Compute G1–G15 on development+validation for every variant.
2. Eligible variants: G2, G3, G4 (DSR ≥ 0.95 with N = 7), G7 and G13 pass, and the variant is executable
   at USD 150.
3. Sizing is not a trial; it is derived. Choose exposure k from {1.0, 0.75, 0.5, 0.33, 0.25}, the largest
   value whose block-bootstrap 95th-percentile max drawdown on development+validation is ≤ 10% (G8).
   The remainder is held in cash.
4. Pick the eligible variant with the highest development+validation Sharpe at its sizing. Ties go to fewer
   positions.
5. Evaluate the lockbox once. If anything fails, the outcome is **"no strategy qualifies: preserve
   capital"**.

Any selected strategy still needs: an owner-approved scope change (equity/ETF buys are outside GR-06
today) → R1 shadow → R2 → R3 (VALIDATION_PLAN §8). Live trading stays disabled.
