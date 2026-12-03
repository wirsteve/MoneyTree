---
name: compounding-research
description: Use when researching, comparing, sizing or proposing any MoneyTree trading strategy, profit target, stop, holding period or position size, or answering "how do we grow the account", "what win rate do we need", "is 2% a trade good", "how much should we put in each trade", "can we do this with $150" — especially when a high win rate, a fixed profit target or a popular strategy is offered as evidence of edge.
---

# Compounding-first strategy research

## Core principle
MoneyTree maximises **long-run compounded account growth subject to a small probability of hitting the
drawdown halt**. It does not maximise profit per trade, win rate or Sharpe. Every claim about a strategy is
stated at the **account** level, after **all costs**, with the **probability of exhausting the account**,
at the account's **current capital**.

## Required for every strategy claim
| # | Rule | How |
|---|---|---|
| 1 | **Separate position return from account return.** | Account return = fraction of account in the position × position return (`growth.account_return`). Say both. A +10% trade with 25% of the account is +2.5%. |
| 2 | **Win rate is not edge.** Report the break-even win rate next to the win rate. | p* = (avg loss + cost) / (avg win + avg loss) (`growth.breakeven_win_rate`). For a plan with reward:risk R, p* = 1/(1+R) before costs. Give the Wilson 95% interval of the win rate (`growth.wilson_interval`). Edge exists only if the lower bound beats p*. |
| 3 | **Growth, not average return.** | Rank by median compounded wealth or E[log(1 + f·r)] × trades per year (`growth.log_growth`, `growth.simulate`). Volatility drag makes the average return overstate growth. |
| 4 | **Size from ruin risk, not conviction.** | Choose the largest fraction whose resampled P(equity ever ≤ 80% of start within the horizon) ≤ 5% (`growth.largest_safe_fraction` or the study's k-grid). Full Kelly breaches the halt about 80% of the time (0.8^(2/1−1)); the 5% budget allows about 0.14× Kelly. Cash accounts cap the fraction at 1. |
| 5 | **All costs and account mechanics.** | Spread and slippage on both sides (default 5 bps per side for top ETFs; stress 10 bps). Fees. **Buys only from settled cash (T+1)**: no good-faith violations, and sale proceeds can't fund a buy that day. USD 1 minimum dollar order; fractional shares for ETFs only. |
| 6 | **Frequency is bounded.** | Trades per year ≤ signals per year and ≤ 252 / (holding days + settlement days). Per-trade cost × frequency is a fixed drag; compute it. |
| 7 | **Executable at today's capital.** | Never require a deposit. If a strategy only works at a larger balance, it goes into the capital-tier table (`docs/STRATEGY_SELECTION.md`) as "unlocked at USD X". It is not proposed now. |
| 8 | **Evidence discipline** (with `options-backtest-integrity`). | Pre-register before running; count every variant; completed bars only (a bar counts once its close has happened); fills at the next open, or at the signal close only as a labelled sensitivity; stop checked before target when both lie inside one bar; lockbox evaluated once by `moneytree.validation`. |
| 9 | **Test claims on data before reasoning about them.** | If the repo has the data (`data/raw/`, `evidence/research/e1_targets.json`, the backtesters), measure the claimed rule rather than assuming the stop is always hit in full. Label any stylised win/loss model as such. |
| 10 | **Report uncertainty.** | Confidence intervals, number of trades, years covered, stress periods, and "insufficient evidence" when the sample is small. A strategy with 30 trades is an anecdote. |

## Don't
- Don't treat 2% (or any number) as a required target. Targets and stops are outputs of the research.
- Don't propose a high-win-rate, small-target, wide-stop plan without showing p* and the left tail. These
  plans have negative skew: many small wins, rare large losses.
- Don't rank by Sharpe alone, by best backtest CAGR, or by the best cell of a grid you searched.
- Don't let an AI score ("Trade Score 82/100", "Strong Buy") stand in for measured expectancy.
- Don't copy politician, 13F or other copy-trading signals without a pre-registered test. Their
  disclosures are 30–45 days late.
- Don't fetch live data from unofficial endpoints in the production path.

## Red flags
- "This strategy wins 85% of the time" with no break-even win rate or loss size.
- "Just add more money and it works."
- Same-bar fills, no settlement model, or "assume we can reinvest immediately".
- A sizing rule of "all in" or "Kelly" without a halt-probability figure.
- An exit tuned on the same data it is reported on.

## Where the tools are
`src/moneytree/validation/growth.py` (compounding, Kelly, ruin, Wilson) · `src/moneytree/backtest/swing.py`
(short-horizon, settled cash) · `src/moneytree/backtest/allocation.py` (monthly allocation) ·
`src/moneytree/validation/study_v2.py` (gates, sizing, selection) · `docs/research/METHODOLOGY.md`.

## Attribution
Ideas adapted (not code copied) from MIT-licensed repositories reviewed 2026-12-03, see
`SKILLS_INVENTORY.md` §1.6: jakeschincariol/day-trader-skill @ `3d0f4ef6`: break-even 1/(1+R), stop-first
intrabar ordering, prior-sessions-only resampling, completed-bar rule. jakeschincariol/trader-skill
@ `5189e79b`: min-of-limits sizing in integer cents.
