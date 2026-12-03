# Research notes — brokerage, regulation and policy (2026-12-03)

Engineering research, not legal or tax advice. Markers: **[V]** verified on an official source · **[3P]** third-party source · **[I]** inference/prior knowledge, not re-verified. Robinhood help pages carry no "last updated" date and may change.

## 1. Robinhood Trading MCP ("Agentic Trading")

| Topic | Finding |
|---|---|
| What | Hosted MCP server (Streamable HTTP) at `agent.robinhood.com/mcp/trading`; no REST API [V] |
| Status | Beta launch 2026-05-27 (equities); product page now lists equities, options, crypto; no GA announcement found [V] |
| Auth | OAuth 2.1 auth-code + PKCE, dynamic client registration, public clients, refresh tokens; **single scope `internal`**, no read-only scope [V, from public OAuth metadata; independently re-verified by the architect 2026-12-03 — unauthenticated GET on the endpoint returns 405, protected-resource and authorization-server metadata list only `internal`]; token lifetimes undocumented |
| Approvals | Trade approvals off by default for MCP accounts, but "certain trades may still require your approval" (unspecified) [V] |
| Account | Trades only in a dedicated "Agentic (MCP)" individual account; **agent gets read access to all the owner's Robinhood accounts** [V]; account may default to limited margin unless margin agreement deselected [V for built-in agent setup; unverified for MCP] |
| Options tools | chains, instruments, real-time quotes, historicals, positions/orders, review/place/cancel option order, exercise [V] |
| Limitations | **"Agents cannot place multi-leg options orders"** [V]; no order modify; Greeks/IV undocumented; no settled-cash field documented; no sandbox; no published rate limits |
| Terms | Customer Agreement rev. 2026-11-02: §29.1 written consent required to use the API Package or develop Licensee Products; §29.7 personal use, connectivity not guaranteed, possible adverse execution; §29.8 AI-agent orders final and binding, user solely responsible [V] |
| Other APIs | Only official public trading API is the Crypto Trading API; no official equities/options REST API. Unofficial libraries (robin_stocks) excluded |

Verdict: not suitable today as the execution venue for an unattended, deterministic, risk-gated options system.

Sources: https://robinhood.com/us/en/support/articles/onboarding-an-external-agent/ · https://robinhood.com/us/en/support/articles/trading-with-your-agent/ · https://robinhood.com/us/en/support/articles/agentic-trading-overview/ · https://robinhood.com/us/en/support/articles/setting-up-an-agent/ · https://robinhood.com/us/en/newsroom/robinhood-is-now-open-to-agents/ · https://robinhood.com/us/en/agents/external-agents · https://cdn.robinhood.com/assets/robinhood/legal/Robinhood-Customer-Agreement.pdf

## 2. Alternative brokers (summary)

| Broker | Multi-leg | Cash-account spreads | Sandbox | Unattended auth | Notes |
|---|---|---|---|---|---|
| Tradier | Yes (2–4 legs, OCO/OTO, modify) | **No** — cash: long options, covered calls, CSPs only [V, help centre] | Yes | Personal access token [V]; expiry to confirm | Pro USD 10/mo, USD 0 equity-option commissions; Greeks hourly via ORATS; 60 trading calls/min |
| tastytrade | Yes | No (cash: single-leg long, covered calls, CSPs) [V] | Yes | OAuth refresh tokens do not expire [V] | Options-centric, streaming Greeks |
| Alpaca | Yes (`mleg`) | No true cash account [3P] | Yes | API keys [I] | Real-time OPRA needs paid plan |
| IBKR | Yes | Unverified | Yes | Gateway re-login periodically [I] | Powerful, operationally heavy |
| Schwab | Yes | Unlikely [I] | No | Refresh token 7 days then human login [3P] | Excluded for unattended use |
| E*TRADE | Yes | — | Yes | Token expires daily [V] | Excluded |
| Public.com | Yes (≤6 legs) | `useMargin=false` cash-only buying power [V] | No | Secret key → short-lived token [V] | Newer; no paper |

Sources: https://support.tradier.com/kb/guide/en/funds-available-to-trade-with-YYcVFd8oSx/Steps/5170359 · https://docs.tradier.com/docs/trading · https://tradier.com/individuals/pricing · https://developer.tastytrade.com/docs/authentication/oauth2/ · https://tastytrade.com/learn/accounts/margin-vs-cash-accounts/ · https://docs.alpaca.markets/docs/options-level-3-trading · https://public.com/api/docs/faq · https://apisb.etrade.com/docs/api/authorization/renew_access_token.html

## 3. Regulation and broker rules

| Topic | Finding | Platform implication |
|---|---|---|
| PDT (FINRA 4210) | SEC approved SR-FINRA-2025-017 on 2026-04-14; PDT designation and USD 25k minimum replaced by intraday margin standard effective 2026-06-04 (phase-in to 2027-10-20) [V]. Never applied to cash accounts | No hard day-trade gate; settled cash is the binding constraint (GR-05) |
| Cash-account rules | Free-riding (Reg T §220.8(c)) → 90-day freeze; good-faith violations; T+1 settlement for equities and options [V] | Own settled-cash ledger; never trade on unsettled proceeds; halt on restriction flags (GR-05) |
| Robinhood cash quirks | Cash accounts can't close and open an option simultaneously (rolls are two orders) [V] | Model rolls as close-then-open |
| Options levels | Robinhood Level 2: long options, covered calls, CSPs; Level 3 (spreads) **not supported in cash accounts** [V] | ADR-003 account-mode decision |
| Expiration | OCC exercise-by-exception at USD 0.01 ITM; FINRA 2360 exercise decision deadline 17:30 ET; Robinhood may close at-risk positions in the last 30 minutes and has a 17:00 ET DNE cut-off [V] | Close before cut-off (GR-07); pin-risk handling |
| Early assignment | American options assignable any time; short ITM calls at risk before ex-dividend when extrinsic < dividend [V] | GR-07 ex-div rule; prefer European index options for short premium |
| Index options | SPX/XSP European, cash-settled, no early assignment; §1256 60/40 tax treatment [V] | Preferred underlyings for multi-leg structures |
| Registration | Trading own account is not investment-adviser activity; changes if managing others' money or selling signals [V] | Charter prohibits both |
| Market Access Rule 15c3-5 | Applies to brokers, not customers [V] | Broker controls may still reject orders |
| Manipulation | Spoofing, layering, wash trades prohibited for everyone [V] | Rate limits, no place-and-cancel loops (GR-14) |
| Wash sales | Apply to options and across all the owner's accounts incl. IRAs [V, IRS Pub 550] | Cross-account wash-sale warning (FR backlog); tax advisor |

Sources: https://www.finra.org/rules-guidance/notices/26-10 · https://www.finra.org/investors/insights/intraday-margin-requirements · https://www.sec.gov/oiea/investor-alerts-and-bulletins/ib_cashaccounts · https://www.ecfr.gov/current/title-12/chapter-II/subchapter-A/part-220 · https://robinhood.com/us/en/support/articles/settlement-and-buying-power/ · https://robinhood.com/us/en/support/articles/360001214663 · https://robinhood.com/us/en/support/articles/expiration-exercise-and-assignment/ · https://robinhood.com/us/en/support/articles/index-options/ · https://www.finra.org/rules-guidance/rulebooks/finra-rules/2360 · https://www.optionseducation.org/referencelibrary/faq/options-exercise · https://www.irs.gov/pub/irs-pdf/p550.pdf · https://www.sec.gov/files/rules/final/2010/34-63241-secg.htm

## 4. Anthropic policies

| Document | Finding | Implication |
|---|---|---|
| Usage Policy (effective 2026-11-12) | Finance is a high-risk area for personalised investment recommendations (qualified human review required); exclusions include applying fixed rules with no model judgment and carrying out a decision a person already made | Deterministic production; owner approves each strategy version (ADR-001, ADR-011) |
| Consumer Terms (effective 2025-10-08) §3 | Prohibits relying on the services to buy or sell securities; prohibits automated access except via API key | No consumer-plan Claude in any runtime path; scheduled research uses an API key |
| Commercial Terms | No securities clause; customer evaluates outputs | Research agents run under API key |

Sources: https://www.anthropic.com/legal/aup · https://www.anthropic.com/legal/consumer-terms · https://www.anthropic.com/legal/commercial-terms

## 5. Items to confirm with the broker or a professional
1. Robinhood: whether a non-AI program calling the Trading MCP needs §29.1 written consent (only relevant if Robinhood is reconsidered).
2. Tradier: personal-token expiry; whether a login can be restricted to one account; index-option fees; spreads permitted in a margin account at the owner's options level.
3. Tax advisor: cross-account and IRA wash-sale tracking; "substantially identical" options; §1256 treatment; trader tax status; state tax.
4. Securities counsel: only if the owner ever shares signals, code or manages others' money.
