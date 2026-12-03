# Robinhood connector: read-only verification checklist

Run by Claude in the first Claude Code session started **after** the owner adds the connector
(`docs/owner/connect-robinhood.md`). Read-only: no `place_*`, `cancel_*`, `exercise_*` or money-movement tool
is called. In development sessions `.claude/settings.json` denies MCP tools whose names contain `order`,
`place_`, `cancel_`, `exercise_` and money-movement words. Order-history and `review_option_order` calls are
therefore also blocked here by design. They are verified later in the desk environment.

Pre-check (done 2026-12-03, no login): Robinhood's OAuth metadata advertises dynamic client registration
(`/oauth/trading/register`), PKCE S256, public clients and the single scope `internal`. claude.ai's custom
connector therefore needs only the URL.

| # | Check | How | Pass when |
|---|---|---|---|
| V1 | Connector loaded | Tool list contains `mcp__Robinhood__*` (or another server name containing "robinhood") | Tools present; server name contains "robinhood" (guard recognition) |
| V2 | Authentication | Call one read tool (accounts) | Returns data, no auth error |
| V3 | Tool inventory | List every tool name and input schema; save to `trading-desk/schemas/robinhood-tools-<date>.json` | Saved; sha256 recorded below |
| V4 | Guard coverage | Classify every tool with `riskgate.guard.decide` (desk_mode off and on) | Every write tool is blocked outside desk mode; exercise and money-movement tools are always blocked; no unknown write tool is allowed |
| V5 | Account visibility | Accounts tool | Agentic account identifiable as cash (no margin); other accounts visible read-only (expected). Account numbers are **not** written anywhere |
| V6 | Buying power / settled cash | Portfolio / account tool | Field for settled cash or cash available for options identified, to source `free_settled_cash` |
| V7 | Equity quotes | Quote tool on SPY and one $8–30 stock | Bid/ask/last present, timestamp fresh |
| V8 | Option chains | Chain + quotes tool, puts 30–45 DTE | Strikes, expirations, bid, ask, volume (and open interest if available); note whether Greeks/IV are returned |
| V9 | Positions | Option positions tool | Fields for direction, quantity, average price mapped to the snapshot schema |
| V10 | Order schema | Read `place_option_order` input schema (no call) | Field names for side/effect, price, quantity, TIF, legs mapped; guard aliases updated if needed |
| V11 | Planner dry run | Build a snapshot from V6–V9 and run `python -m moneytree.desk plan` | Exit 0; plan is sensible; no orders sent |

## Results
_Not yet run._
