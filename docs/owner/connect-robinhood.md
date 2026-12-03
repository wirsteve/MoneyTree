# Connect Robinhood to Claude (no local install needed)

Everything is done in a web browser and the Robinhood app. Claude never sees your Robinhood password
or token: you log in on Robinhood's own page and Robinhood gives Claude a token directly.

## 1. claude.ai: add the connector and open the MCP account (about 5–10 minutes)
For external agents, the connection starts from Claude, not from the Robinhood app. The separate
Agentic (MCP) account is opened during the Robinhood login (Robinhood help: "Onboarding an external agent").
You need an existing Robinhood individual investing account in good standing.

1. In a browser, sign in to claude.ai and go to **Settings → Connectors**
   (direct link: https://claude.ai/customize/connectors).
2. Click **Add custom connector** and fill in:
   - **Name:** `Robinhood`. The name must contain "Robinhood": the MoneyTree guard uses it to recognise
     Robinhood tools.
   - **URL:** `https://agent.robinhood.com/mcp/trading`
   - Leave the advanced/OAuth fields empty. Robinhood registers the client automatically
     (verified from its public OAuth metadata).
3. Click **Add**, then **Connect**. A Robinhood login page opens. Sign in.
4. Robinhood prompts you to **open an MCP account**. Follow the on-screen onboarding:
   - If a **margin agreement** checkbox appears, **deselect it** so the account is cash. Robinhood's
     built-in-agent flow selects it by default; the external-agent pages don't say either way.
   - Approve access for Claude.
5. If claude.ai shows per-tool permissions for the connector, set `place_*` / `cancel_*` to
   **ask before use** and **never allow** anything named exercise, transfer, deposit or withdraw.

## 2. Robinhood app: safety settings on the new MCP account (about 2 minutes)
1. **Trade approvals are OFF by default for MCP accounts.** Turn them on: select the **MCP** account tab
   → tap your connected agent (**Agent Settings**) → **Safety Controls** → **Trade approvals** on.
2. Funding: the agent can only trade money deposited into the MCP account. Leave it empty during
   read-only verification. Fund it only when you authorise live trading.
3. Options access: if the MCP account has no options approval yet, apply in the app (Level 2 is enough:
   buying calls/puts and cash-secured puts). Multi-leg orders are not available to agents anyway.

## 3. Start a new Claude Code session on MoneyTree
Connectors load only when a session starts. Open https://claude.ai/code, choose the **MoneyTree**
repository, and send: *"Robinhood is connected. Capture and pin the tool schemas (read-only)."*
That session will:
- list the Robinhood tools and pin their input schemas so the guard can read real orders
  (until then it blocks any order it cannot read);
- read your agent account (positions, buying power) and a few option chains to validate the planner;
- place **no orders**. Development sessions are blocked from trading by `.claude/settings.json`
  and by the guard's desk-mode check.

## Important
- **Only trade through the desk.** The plain Claude chat at claude.ai has the same connector but
  **no MoneyTree guard**, so it has no limits or kill switch. Don't ask regular Claude chats to trade.
- The connector can **read all your Robinhood accounts** (Robinhood offers no narrower permission).
  It can only **trade** in the Agentic account.
- **Emergency stop:** disconnect the agent in the Robinhood app, or remove the connector at
  claude.ai → Settings → Connectors.

## Later, when validation is complete and you authorise live trading
These are one-time steps. Claude prepares them; each one needs your click or approval:
1. On GitHub (web), merge the MoneyTree branch into `main`. The guard refuses opening orders unless its
   code and limits match `main`, so only safeguards you merged can trade.
2. On GitHub (web), replace `.claude/settings.json` with `trading-desk/settings.proposed.json`.
   This turns on the guard hook. Claude is not allowed to edit that file.
3. Approve the **"MoneyTree Desk" cloud environment** that Claude proposes. It sets `MONEYTREE_DESK=1`,
   and only sessions in that environment can place orders.
4. Approve the **scheduled desk runs**. Claude proposes two weekday runs: a morning entry run and an
   afternoon management run. Push notifications go to your phone only when something needs you.
