# Connect Robinhood to Claude (no local install needed)

Everything is done in a web browser and the Robinhood app. Claude never sees your Robinhood password
or token: you log in on Robinhood's own page and Robinhood gives Claude a token directly.

## 1. Robinhood app: create the agent account (about 5 minutes)
1. In the Robinhood app, open the agentic trading setup ("Onboarding an external agent" in Robinhood Help).
2. Create the dedicated **Agentic (MCP)** account. **Deselect the margin agreement** so it is a cash account.
3. Enable options trading on that account (Level 2: buying calls/puts and cash-secured puts).
4. Fund it with only what you are prepared to put at risk. This separate account is the hard cap on
   what the desk can lose.
5. Keep **trade approvals ON** for now: Robinhood will push you a notification for each trade to approve.

## 2. claude.ai: add the connector (about 2 minutes)
1. In a browser, sign in to claude.ai and go to **Settings → Connectors**
   (direct link: https://claude.ai/customize/connectors).
2. Click **Add custom connector**.
3. Fill in:
   - **Name:** `Robinhood`. The name must contain "Robinhood": the MoneyTree guard uses it to recognise
     Robinhood tools.
   - **URL:** `https://agent.robinhood.com/mcp/trading`
   - Leave the advanced/OAuth fields empty. Robinhood registers the client automatically.
4. Click **Add**, then **Connect**. A Robinhood login page opens. Sign in and approve access.
5. If claude.ai shows per-tool permissions for the connector, set the order tools (`place_*`,
   `cancel_*`) to **ask before use** and **never allow** anything named exercise, transfer, deposit
   or withdraw.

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
