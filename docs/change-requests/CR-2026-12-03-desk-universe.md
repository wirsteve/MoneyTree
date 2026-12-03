# CR-2026-12-03 — Desk universe compatible with the collateral limit

Status: **Draft, awaiting owner decision.** Nothing changes until the owner merges a `limits.toml` change to `main`.

## 1. Requirement affected
FR-01 (watchlist) and GR-04 (`max_csp_collateral_usd`).
Current: `watchlist = ["SPY", "QQQ", "IWM"]`, `max_csp_collateral_usd = 2500`.

## 2. Evidence
One contract's cash-secured-put collateral is the strike × 100. At a 0.20–0.30 delta, the strike is roughly
70–95% of spot, so each contract needs roughly 70–95 × the share price. SPY, QQQ and IWM each trade far above
$36 (the most a $2,500 cap allows), so **no CSP on the current watchlist can pass the guard.** The planner
reports this on every run (RF-007). Long options are not planned (no validated edge), so the desk currently
can only manage and close positions.

## 3. Options (owner chooses one)
| Option | Change | Risk |
|---|---|---|
| A (recommended) | Replace the watchlist with 5–10 liquid optionable underlyings priced about $8–30, chosen by rule: tight option spreads, daily option volume, no pending corporate events. Keep $2,500 collateral. | Single-stock event risk (earnings). Mitigation in the planner backlog: skip expirations spanning earnings. Worst case per contract is the strike × 100 minus the credit, still ≤ $2,500. |
| B | Raise `max_csp_collateral_usd` to fit IWM (about $20–25k per contract) | Much larger per-position loss; needs a correspondingly funded account. Not recommended at this stage. |
| C | No change | The desk stays idle for new trades. |

## 4. Alternatives considered
Index options such as XSP are European and cash-settled, but a CSP on XSP still needs strike × 100 of
collateral (≈ $60k). Spreads would make them affordable but need a margin account (ADR-003 option B).

## 5. Tests
The guard tests already cover symbols outside the watchlist (`FR-01`) and collateral above the limit
(`GR-04`). A new watchlist only changes the data, not the checks.

## 6. Procedure
Once Robinhood is connected, a read-only session scans candidate underlyings (price, option spread, volume)
and proposes the exact list here, with the data. The owner approves by merging the `limits.toml` change.
Rollback: revert that commit on `main`.
