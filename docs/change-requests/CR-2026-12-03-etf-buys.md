# CR-2026-12-03 — Let the desk buy one ETF (SPY) by dollar amount

Status: **Draft, awaiting owner approval.** Nothing changes until the owner applies
`CR-2026-12-03-etf-buys.patch` and merges it to `main`. That merge is the approval (SR-03). The guard
only allows opening orders while `src/riskgate` and `trading-desk/limits.toml` match `main`.

Why this is a proposal and not a commit: it makes the guard **accept orders it rejects today** (buying
stock or ETFs). Under the `guardrail-change-control` skill, an AI session may draft that change but must
not apply it. In the session that drafted it, the auto-mode safety classifier also refused the edit to
`src/riskgate`. Because the owner merges it, a person, not the AI, turns this capability on.

## 1. Requirement affected
GR-06 (permitted instruments) and GR-10/GR-11 (per-order limits and hard ceilings).

| Item | Current | Proposed |
|---|---|---|
| `place_equity_order` buy | always blocked ("buying stock is not part of this platform") | allowed only if every check below passes |
| `allow_equity_buys` | — | `true` in `limits.toml` (default `false` in code) |
| `equity_watchlist` | — | `["SPY"]` (an empty list allows nothing) |
| `max_equity_order_usd` | — | `60` (hard ceiling `1,000` in `limits.py`) |
| Equity sells | always allowed | unchanged |

Checks on every buy (all must pass, otherwise blocked with a reason code):
- `desk_mode` (MONEYTREE_DESK=1 desk environment only; ADR-014)
- the guard code and limits equal `main` (SR-03)
- the cross-run state is readable (GR-14)
- kill switch off (GR-16)
- regular market hours (GR-15)
- the daily cap on opening orders, which counts buys (GR-14)
- duplicate within five minutes (GR-13)
- the agentic account only (GR-01)
- symbol on `equity_watchlist` (FR-01)
- market or limit order only: no stop, trailing or extended-hours orders (GR-12, GR-15)
- DAY time in force (GR-12)
- order value readable and between USD 1 and `max_equity_order_usd`. The value is the dollar amount, or
  shares × limit price, whichever is larger. A share count without a limit price is blocked because its
  value is unknown (GR-10, GR-13).

## 2. Evidence
- Owner direction, 2026-12-03: trade the USD 150 autonomously; any instrument. At USD 150, only
  fractional-share ETFs are feasible (`docs/STRATEGY_SELECTION.md` tier T0). One option contract costs
  more than the account, and cash-secured puts need the strike × 100 in collateral.
- Rule: M1 (Connors RSI(2) pullback on SPY), pre-registered in
  `strategies/registry/candidates/small-account-v2.md`. Results:
  `evidence/strategies/small-account-v2/20261203T153732Z/` (2005–2024, next-open fills, 5 bps per side,
  T+1 settled cash):

  | Measure | Value |
  |---|---|
  | Trades | 160 (about 8 a year) |
  | Win rate | 67.5% [59.9, 74.3] |
  | Break-even win rate | 55.1% |
  | Expectancy per trade | +0.32% |
  | Worst trade | −9.4% |
  | Average hold | 2.5 days |

  At k = 0.33 of equity, the three-year median is USD 153.84 (5th–95th percentile: 146.89–160.91).
  P(halt) = 0.
- **The rule is not validated.** It failed G4 (deflated Sharpe 0.46 against a 0.95 requirement with 11
  trials). Its edge can't be told apart from luck across the variants tested. The owner accepts this for a
  live trial at the ruin-constrained size (ADR-017).
- Spread: SPY quotes at about 0.2 bps half-spread (`docs/research/spread-calibration-2026-12-03.md`).

## 3. Risk analysis
| Failure the old rule prevented | With this change | Severity / likelihood |
|---|---|---|
| The agent buys a stock it chose itself | Only symbols on `equity_watchlist` (SPY) | Low: one deep, liquid ETF |
| An oversized buy | At most USD 60 per order, at most 3 opening orders a day, capped at USD 1,000 in code | One buy ≈ 40% of the account at most |
| Buying with unsettled cash (good-faith violation) | The desk plan buys only from `free_settled_cash`; the guard can't see settlement | Medium: depends on the snapshot. The desk instructions tell the agent to use the smaller figure when unsure. |
| A loss on a position | M1's worst trade was −9.4% × USD 49.50 ≈ USD 4.67 (3% of the account). A −20% SPY gap ≈ USD 10. | Bounded by size |
| Data copy errors (the agent transcribes bars) | `check_bars`: date order, gaps, OHLC consistency, moves over 15%, staleness. The quote must be within 5% of the last close, with a spread ≤ 50 bps. | Fails closed |
| The account drifts down | G16 halt: no new positions at equity ≤ USD 120 (80% of start), plus an owner alert | Bounded |

`RISK_REGISTER.md`: R-66 (unvalidated live rule) and R-67 (data transcribed by the desk agent).

## 4. Alternatives considered
- **Do nothing.** The desk stays idle at USD 150. Capital is preserved, but the owner's direction is not
  met.
- **Options at USD 150.** Not feasible (see §2).
- **C2 (GTAA-5 trend) instead of M1.** Similar median (USD 155.49 against 153.84). It needs 5 symbols and
  monthly rebalancing. M1 has the clearer per-trade evidence: the win-rate lower bound is above break-even.
  C2 is a candidate for the next CR.
- **A larger size (k = 1).** Three-year median USD 161 and P(halt) 0.7%. But the 95th-percentile drawdown
  breaches G8. That is the owner's call; it is not proposed here.
- **Same-day "day trading".** No tested rule shows an intraday edge. A cash account can also make only
  one round trip per settled dollar per day. Not proposed.

## 5. Tests (in the patch)
`tests/unit/test_riskgate_equity.py`, 21 tests:
- a buy is allowed within limits, and counts as an opening order;
- a buy is blocked by default, off the watchlist, from another account, at USD 60.01, under USD 1, at an
  unreadable or missing value, for a share count with no price, for stop and trailing orders, with GTC,
  in extended hours, with an unknown side, when halted, after hours, when unverified, when the state is
  unknown, as a duplicate, and outside desk mode;
- sells are still allowed when halted;
- a property test: no amount above the cap passes;
- `limits.toml` values are clamped to the ceiling.

The patch also keeps all existing guard tests green (131 pass with it applied). The desk-plan side
(`tests/unit/test_desk_etf.py`, 14 tests) is already committed. Without the patch, it proves that the
plan proposes no buy, because the guard pre-check refuses GR-06.

## 6. Rollback
Revert the merge commit on `main`, or set `allow_equity_buys = false` in `limits.toml` on `main`.
Immediate stop at any time: create `trading-desk/KILL` on `main` (sells still work), or disconnect the
agent in the Robinhood app.

## How the owner applies it
In a terminal on any machine with the repository:
```bash
git switch claude/peaceful-einstein-vwsnpx && git apply docs/change-requests/CR-2026-12-03-etf-buys.patch && git commit -am "Apply CR-2026-12-03-etf-buys (owner)"
```
Or tell a Claude session explicitly to apply this CR's patch. The session's safety checks may still ask
you to confirm.
