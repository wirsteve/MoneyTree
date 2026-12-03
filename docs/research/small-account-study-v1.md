# Small-account study v1: what can USD 150 credibly trade?

Date: 2026-12-03 · Spec (pre-registered before any backtest): `strategies/registry/candidates/small-account-v1.md`
Evidence: `evidence/small-account-v1/devval/` (results.json and manifest.json; data hashes in the manifest)
Code: `moneytree.research.small_account_v1`, `moneytree.backtest.*`, `moneytree.validation.stats`

## Verdict
**No strategy qualifies. Preserve capital and keep researching.** None of the seven pre-registered
variants passed the validation gates on 2005–2024 data, so the lockbox (2025-01 to 2026-11) was **not
opened**. It stays clean for future versions. This is the outcome the selection rule fixed in advance,
not a judgement call.

## Why options are not the answer at USD 150 (structural, not a backtest result)
The guard caps any single position's maximum loss at 5% of equity (GR-11), which is USD 7.50 today.

| Structure | Max loss per position | Equity needed under the 5% cap | At USD 150 |
|---|---|---|---|
| Long call/put (cheapest liquid contract ≈ USD 10–20) | Premium | ≈ USD 200–400 | ❌ |
| Long SPY ATM 30-day option (≈ USD 1,630/contract today, VIX 18.4) | Premium | ≈ USD 33,000 | ❌ |
| Cash-secured put, USD 5 strike | ≈ USD 490 | ≈ USD 9,800 | ❌ |
| Fractional ETF allocation (each ETF ≤ 10% of equity at a 50% stress loss) | Position × stress loss | ≈ USD 10 | ✅ feasible |

Options that are cheap enough to fit (≤ USD 0.075 per share) are far out of the money. The USD 0.01 tick
alone is 13% or more of their price; real chains show worse (Ford 10.5P on 2026-12-03: 0.17/0.21, a 21%
spread). Cheap options are not good opportunities, as you said.

## Results on development + validation data (2005–2024, net of costs)
Annualised figures at full exposure (k = 1) unless noted. Sharpe CI is a 95% circular block bootstrap.
DSR is the deflated Sharpe with N = 7 trials (gate G4 needs ≥ 0.95).

| Variant | CAGR | Sharpe [95% CI] | Max DD | Walk-forward windows positive | DSR | Sizing k for DD95 ≤ 10% | Outcome |
|---|---|---|---|---|---|---|---|
| B0 SPY buy & hold (benchmark) | 10.4% | 0.61 [0.23, 1.04] | 55% | 84% | — | none | benchmark |
| C1 SPY 10-month trend | 7.9% | 0.67 [0.26, 1.07] | 26% | 74% | 0.67 | none (DD95 12% at k = 0.25) | ❌ G4, G8 |
| C2 GTAA-5 trend | 4.5% | 0.59 [0.20, 0.99] | 15% | 74% | 0.54 | 0.25 (CAGR 1.2%, DD95 8%) | ❌ G4 |
| C3 Dual momentum top-1 | 6.6% | 0.37 [−0.04, 0.79] | 69% | 68% | 0.11 | none | ❌ G4, G8 |
| C4 Dual momentum top-3 | 8.9% | 0.53 [0.11, 0.94] | 51% | 74% | 0.35 | none | ❌ G4, G8 |
| C5 Dual momentum top-3, 6-month | 7.2% | 0.45 [0.04, 0.89] | 51% | 63% | 0.23 | none | ❌ G4, G8 |
| O1 Long SPY call in uptrend | +3.4% mean per trade on premium, t = 0.86, 193 trades | — | — | — | 0.04 | — | ❌ not significant; not executable |
| O2 Long SPY put in downtrend | −13.2% mean per trade, t = −1.26, 46 trades | — | — | — | 0.01 | — | ❌ negative; not executable |

Other gates: G3 (2× slippage) stayed positive for all C variants (breakeven slippage 0.7%–5% per side).
G13 passed (very liquid ETFs at USD 1–150 orders). G14 failed for every C variant: buying ETFs is outside
GR-06 today, so the production guard rejects these orders. G5 (PBO) was not run. Every O1/O2 entry was
rejected by the guard (GR-10: premium above the per-position limit), as expected. G15: the run is deterministic (see the manifest; two
runs give identical results.json SHA-256 76f1e297…94ab).

Stress periods for C2 at k = 0.25: Feb 2018 −0.6%, Q4 2018 −1.4%, Mar 2020 +0.2%, 2022 −1.5%.

## What this means
- The best-known systematic effects (trend, momentum) are real but modest. With seven variants tried,
  none is distinguishable from luck at the 95% level demanded by G4. This is the multiple-testing bar
  doing its job.
- Meeting the capital-preservation rule (halt at a 20% drawdown) forces most of the account into cash.
  The one variant that met it (C2 at 25% exposure) compounds at about 1.2% a year.
- **Compounding alone cannot unlock options in a useful horizon.** USD 150 → USD 200 (cheapest long
  option under the 5% rule) takes ~3 years at 10%/yr or ~24 years at 1.2%/yr. USD 150 → USD 9,800
  (cash-secured puts) takes ~44 years even at 10%/yr. This is arithmetic, not a model output. The
  platform will not pretend otherwise or loosen safeguards to speed it up.

## Limitations
- Option results are a Black-Scholes proxy priced with VIX: no skew and no historical quotes. Real
  option history needs a paid data source (ADR-004, owner cost decision).
- The ETF universe has survivorship bias (ETFs delisted before 2026 are missing). Single stocks were not
  tested because point-in-time membership data isn't available for free.
- Yahoo data isn't redistributable. The raw cache is git-ignored; hashes are in the manifest.
- Dollar premiums in the option backtest use dividend-adjusted prices (understated for early years);
  returns on premium are unaffected.
- Cash earns 0% in the model. Robinhood interest on idle cash would add a little to every variant.

## Next research (v2: pre-registered separately; every new variant counts as a trial)
1. **Longer history** (SPY and sector data back to 1993–1999) for C1/C2-type rules. More data raises
   the statistical power behind the G4 failures.
2. **Volatility-targeted sizing** (scale exposure to a target volatility) instead of fixed k. It
   addresses G8 directly; known from the literature (Moreira & Muir 2017).
3. **Live shadow tracking** of the closest candidate (C2) at zero risk. Monthly signals are recorded
   to build an out-of-sample record that no backtest can provide.
4. Re-run the tier ladder each desk run with live market inputs, so structures unlock automatically if
   equity grows.
