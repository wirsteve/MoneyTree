# Slippage calibration — live ETF quotes, 2026-12-03 15:36 UTC (10:36 ET)

Source: Robinhood MCP `get_equity_quotes` (read-only), one snapshot, regular session. Half-spread = (ask − bid) / 2 / mid.

| ETF | Bid | Ask | Half-spread (bps) |
|---|---|---|---|
| SPY | 736.39 | 736.42 | 0.2 |
| QQQ | 669.39 | 669.43 | 0.3 |
| IWM | 275.66 | 275.68 | 0.4 |
| DIA | 510.06 | 510.12 | 0.6 |
| MDY | 671.59 | 671.80 | 1.6 |
| EFA | 101.82 | 101.83 | 0.5 |
| EEM | 60.34 | 60.35 | 0.8 |
| TLT | 79.98 | 79.99 | 0.6 |
| GLD | 344.63 | 344.65 | 0.3 |
| XLE | 63.17 | 63.18 | 0.8 |

**Conclusion.** Study v2 charges 5 bps per side (stress 10 bps). That is 3–25× the quoted half-spread, which
leaves room for opening-auction prints, intraday drift between signal and fill, and fractional-share
execution (Robinhood fills fractional orders as a principal; execution quality is unpublished per order).

**Limitations.** This is a single mid-morning snapshot. Spreads widen at the open, near the close and in
stress (March 2020). R1 shadow mode must log the quoted spread at every planned fill and compare it with
the model (VALIDATION_PLAN §9 slippage trigger).
