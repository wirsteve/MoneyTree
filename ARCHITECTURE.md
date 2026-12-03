# Architecture and Technical Design

| Field | Value |
|---|---|
| Status | Draft v0.2 — 2026-12-03 (compounding-first, ADR-015) |
| Decisions | `DECISION_LOG.md` (ADR-001 … ADR-012) |
| Requirements | `REQUIREMENTS.md` |

## 1. Design goals (in priority order)

1. **Bounded loss by construction.** Every order's worst case is known and checked before it can reach the broker (GR-06, GR-08, GR-18).
2. **AI cannot touch money.** No language model sits in, or can modify, the production order path (SR-01 – SR-04).
3. **Fail closed.** Uncertainty → halt → alert (GR-15, GR-17).
4. **One codebase for backtest and production** so that validated behaviour is the behaviour that trades (FR-04, VALIDATION_PLAN G14).
5. **Low operating burden.** One small host, few moving parts, management by exception (OX-*).

## 2. System context

```mermaid
flowchart LR
  Owner((Owner\nphone)) -- passkey, private network --> CC[Command Center]
  Owner -. broker app: revoke token .-> Broker[(Broker API\nTradier - proposed)]
  subgraph PROD[Production host - no AI, no developer access]
    CC
    Prod[Production services]
  end
  Prod -- orders / account state --> Broker
  Prod -- live quotes --> Broker
  Prod -- notifications --> Notify[Push + email]
  Notify --> Owner
  Watch[External dead-man monitor] -. missing heartbeat .-> Owner
  Prod -- heartbeats --> Watch
  subgraph DEV[Development and research - no live credentials]
    Claude[Claude Code / research agents]
    CI[GitHub CI + validation]
    Lake[(Historical data lake)]
  end
  Vendor[(Historical data vendor)] --> Lake
  Claude -- pull requests --> Repo[(Git repository)]
  CI --> Repo
  Repo -- owner-approved release only --> PROD
```

## 3. Planes and trust boundaries

| Plane | Runs where | Contains | May use AI? | Holds which secrets |
|---|---|---|---|---|
| **Research** | Claude Code sessions, scheduled cloud jobs | `moneytree.research`, backtester, data lake (read) | Yes (Claude via API key under Anthropic Commercial Terms, ADR-011) | Historical-data vendor key (read-only) only |
| **Validation** | CI runners | `moneytree.validation`, lockbox holdout, evidence generation | No (deterministic) | Lockbox read key (validator only) |
| **Approval** | Command center | Owner approvals bound to content hashes | No | WebAuthn credentials (owner device) |
| **Production** | Single hosted VM | data, analytics, strategies, riskgate, execution, positions, monitoring, command center | **No** — enforced by import-linter contracts and by the production image containing no LLM SDK | Broker token (executor only), notification keys, DB credentials |

Enforcement of the boundaries:
- **Code level:** import-linter contracts in `pyproject.toml` forbid production packages from importing `moneytree.research` or any LLM SDK, forbid `riskgate` from importing anything except `moneytree.common`, and forbid strategies from importing execution. CI fails on violation (verified by deliberate-violation test).
- **Credential level:** live credentials exist only in the production host's secret store. Development environments, CI and AI sessions never have them (SR-01). AI agents are never configured with a broker MCP server (SKILLS_INVENTORY §1.3).
- **Change level:** production deploys only from a tagged release on `main`; GitHub branch protection requires the owner's review; the deploy job uses a protected environment whose only approver is the owner. AI can open pull requests but cannot merge to `main` or deploy (CI-03, CI-05).
- **Runtime level:** the risk gate loads limits only if the file's SHA-256 is in the owner-approved set (SR-03); approvals are passkey-signed in the command center.

## 4. Production components

```mermaid
flowchart TB
  subgraph Host[Production VM - Docker Compose, one container per component, separate OS users]
    MD[market-data\nquotes, chains, calendars,\nquality + freshness stamps]
    AN[analytics lib\nIV, Greeks, regime]
    SE[strategy-engine\napproved specs only\n-> OrderIntent]
    PM[position-manager\nexits, expiry cut-off,\nex-div, pin risk -> OrderIntent]
    RG[riskgate\nindependent process\nsigns approvals Ed25519]
    EX[executor\nonly holder of broker token\nverifies signature, idempotency]
    RC[reconciler\npositions, orders, cash ledger]
    MON[monitor + watchdog\nheartbeats, degradation,\nsuspension, kill state]
    CC[command-center\nFastAPI + PWA, passkeys]
    RP[reporter\ndaily summary, alerts]
    DB[(PostgreSQL\nappend-only event log\n+ state tables)]
  end
  MD --> SE
  MD --> PM
  AN -. library .- SE
  AN -. library .- PM
  SE -- intent --> RG
  PM -- intent --> RG
  RG -- signed approval or reject+reasons --> EX
  EX -- orders --> BRK[(Broker)]
  BRK -- fills, balances, positions --> RC
  RC --> DB
  RC --> RG
  MON --> DB
  MON -- halt --> RG
  CC -- kill / approvals --> DB
  RP --> DB
  RP --> NT[Notifications]
```

| Component | Responsibility | Key requirements |
|---|---|---|
| **market-data** | Fetch underlying quotes, option chains, dividends/earnings calendars and the exchange calendar; validate; stamp source and as-of time; publish snapshots | DR-01, DR-03, DR-04, GR-15 |
| **analytics** (library) | Pricing (Black-Scholes-Merton, Black-76, American binomial/BAW), IV solver, Greeks, surfaces, realised volatility, regime features. Our own implementation, cross-validated against QuantLib and vollib | FR-02, FR-03, NFR-05 |
| **strategy-engine** | Load approved strategy versions (spec hash in approved registry); at scheduled decision times evaluate regime filters and entry rules; size by max loss; emit `OrderIntent`s. Never contacts the broker | FR-04, FR-08 |
| **position-manager** | For every open position, evaluate exits (profit target, stop, time stop, DTE cut-off), expiration cut-off, ex-dividend rule and pin-risk rule; emit closing intents. Runs even when strategies are suspended or the system is halted | FR-11, GR-07 |
| **riskgate** | Independent process. Evaluates each intent against all GR checks using its own view of exposure (its ledger of approvals + reconciler snapshots); returns either reject + reason codes or an approval token: Ed25519 signature over (intent hash, expiry ≤ 30 s, limits hash). Holds the signing key; executor holds only the public key. Can tighten limits automatically, never loosen | GR-*, SR-03, SR-04 |
| **executor** | Only component holding the broker trading token. Verifies the approval signature, expiry and intent hash; re-checks hard ceilings (defence in depth); enforces idempotency keys and one working order per (strategy, underlying); works limit orders inside the price band; resolves unknown outcomes by querying before any retry | FR-09, FR-10, GR-09, GR-12 – GR-14 |
| **reconciler** | Every ≤ 5 min in market hours plus open/close: compare broker positions, orders and cash with internal state and the settled-cash ledger; detect assignment/exercise; any mismatch → halt | FR-12, GR-05, GR-17 |
| **monitor / watchdog** | Heartbeats from every component; clock drift (NTP); config hash checks; live-vs-validated expectation bands; strategy suspension; owns kill state (fail-closed); sends heartbeats to an external dead-man service so host death is noticed | GR-16, GR-17, FR-14, NFR-01 |
| **command-center** | Mobile-first PWA: dashboard, positions, history, strategies, risk vs limits, health, exceptions inbox, approvals inbox, kill switch (two taps) | OX-01 – OX-05, SR-06 |
| **reporter** | Performance analytics, daily executive summary after close, material-event notifications | FR-13, OX-03, OX-04 |

### 4.1 Order path (the only way an order reaches the broker)

```mermaid
sequenceDiagram
  participant S as strategy-engine / position-manager
  participant R as riskgate
  participant E as executor
  participant B as broker
  participant C as reconciler
  S->>R: OrderIntent (structure, legs, limit, max_loss, idempotency key)
  R->>R: kill state? data fresh? account mode? structure allowed?<br/>settled cash after reserves? limits & ceilings? price band? duplicates?
  alt any check fails
    R-->>S: REJECT + reason codes (logged, counted)
  else all pass
    R-->>E: intent + signed approval (expires 30 s)
    E->>E: verify signature, hash, expiry, ceilings, idempotency
    E->>B: limit order (client order id = idempotency key)
    B-->>E: accepted / rejected / timeout
    E->>B: on timeout: query by client id before any retry
    B-->>C: fills, positions, balances
    C->>R: updated exposure snapshot
  end
```

### 4.2 Kill switch and halt semantics

| State | New opening orders | Closing (risk-reducing) orders | Working orders |
|---|---|---|---|
| RUNNING | allowed (if checks pass) | allowed | — |
| HALT | blocked | allowed (position-manager keeps managing exits) | left working (closing) / cancelled (opening) |
| HALT + CANCEL | blocked | allowed | all cancelled |
| FLATTEN | blocked | all positions closed with protective limit orders, re-priced within band | cancelled first |
| FREEZE | blocked | blocked | all cancelled |

Kill paths (GR-16): (a) command-center button, (b) signed one-tap action in the push notification that calls an authenticated endpoint, (c) owner revokes the API token in the broker's web/app interface (works even if the host is unreachable). Kill state is stored in the database **and** a local file; if either is unreadable the gate treats the state as HALT. Leaving any non-RUNNING state requires an owner passkey action.

Automatic transitions: integrity failures (GR-17) → HALT; daily loss limit → HALT for the day; max drawdown → HALT until owner re-enables; broker restriction flag → FREEZE.

## 5. Broker integration (ADR-003)

- All broker access goes through one interface, `BrokerAdapter` (`moneytree.execution.broker`): `get_account()`, `get_balances()` (incl. settled cash), `get_positions()`, `get_orders()`, `get_order_by_client_id()`, `place_order()`, `cancel_order()`, `get_option_chain()`, `get_quotes()`. No method for money movement exists (GR-02).
- **Broker: Robinhood Agentic Trading MCP** (ADR-003, owner decision), dedicated Agentic account, cash, single-leg orders.
- `RobinhoodMcpBroker` is an MCP client of `agent.robinhood.com/mcp/trading`. The OAuth token lives only inside the guard/executor.
- **MoneyTree guard (MCP proxy).** Claude agents connect to the guard, never to Robinhood. The guard:
  - passes read tools through (quotes, chains, positions, orders, portfolio);
  - exposes order tools only through the risk gate;
  - pins every call to the Agentic account ID;
  - never exposes `exercise_option` or any transfer function.
- `SimulatedBroker` exposes the same tools, for tests, backtests and replay.
- Contract tests compare Robinhood's live tool schemas against the pinned copy, and halt on any change.
- Robinhood-side controls stay on: account isolation, a push notification per trade, the approvals toggle, and the one-tap disconnect.

## 6. Risk gate design (ADR-009)

- Separate package `riskgate`, separate container and OS user, own read-only copy of the limits file, own signing key.
- **Three layers of limits:** code-level hard ceilings (`riskgate/ceilings.py`, change requires review + owner approval) ≥ owner-approved limits file (hash-bound) ≥ strategy-level limits (in the approved spec). The effective limit is the minimum.
- Pure, deterministic check functions: `(intent, account_snapshot, market_snapshot, limits, clock) → Decision(approved | rejected, reasons[])`. No I/O inside checks, which makes them exhaustively testable (100% branch coverage, property tests) and reusable inside the backtester unchanged.
- Exposure is computed from the gate's own ledger of approved intents plus reconciler snapshots; disagreement beyond tolerance → HALT.
- Max-loss computation per structure: long option = premium + fees; cash-secured put = strike × 100 − premium + fees; vertical = width × 100 − credit (credit spread) or debit (debit spread) + fees; iron condor = max wing width × 100 − credit + fees. Unknown structure → reject.

## 7. Data architecture (ADR-004, ADR-006)

- **Historical data lake:** vendor data (proposed ThetaData Standard; ORATS for cross-check) normalised to Parquet partitioned by underlying/date, queried with DuckDB/Polars; every snapshot content-hashed and referenced from evidence manifests; lockbox partition readable only by the validator.
- **Live data:** broker's real-time quotes and chains; IV and Greeks computed by `moneytree.analytics` from live quotes (vendor Greeks used only as a cross-check).
- **Operational store:** PostgreSQL. Append-only `events` table (signals, intents, risk decisions with reasons, orders, fills, reconciliations, owner actions, config/limit hashes) with UPDATE/DELETE revoked at the database role level; derived state tables rebuilt from events. Nightly encrypted backups off-host. Retention ≥ 7 years (NFR-03).
- **Time:** UTC everywhere internally; NYSE/Cboe calendars for sessions, early closes and index-option schedules.

## 8. Strategy representation

A strategy version = declarative spec (YAML validated by pydantic) + deterministic code module + validation evidence. The spec declares: universe filters, decision times, regime filters, structure template (e.g. "short put, 0.20–0.30 delta, 30–45 DTE"), entry rules, sizing (max loss as % of equity), exits, and the expectation bands produced by validation. The approved registry (`strategies/registry/approved/`) stores `{spec hash, code commit, evidence id, owner approval record}`. Production loads only registry entries; backtests load the same spec and code.

Candidate strategy families depend on the capital tier (`docs/STRATEGY_SELECTION.md` §4). All must pass §6 gates and none is assumed to work:
- **Tier T0 (now, USD 150):** fractional-share ETF rules (monthly trend/allocation, short-horizon reversal, calendar effects), executed as dollar-based orders funded from settled cash. Needs an owner-approved extension of the desk guard to ETF orders (GR-06 covers options only today).
- Cash mode, higher tiers: cash-secured puts on liquid, moderately priced ETFs when implied volatility is rich relative to realised volatility; long calls/puts only with a validated directional or volatility edge.
- Defined-risk mode: put credit spreads / iron condors on XSP (European, cash-settled), with regime filters.
- "No trade" is the default outcome when no candidate passes.

## 8a. Compounding research components (ADR-015, REQUIREMENTS §11)

| Component | Plane | Role |
|---|---|---|
| `moneytree.validation.growth` | Validation (stdlib only) | Account vs position return, break-even win rate, expectancy, Kelly (binary, empirical), log growth, growth-security frontier, resampled P(halt)/P(ruin), ruin-constrained sizing, Wilson intervals |
| `moneytree.backtest.swing` | Backtest | Daily-bar short-horizon engine: next-open fills, slippage on both sides, buys only from settled cash (T+1), USD 1 minimum, fractional shares; near-close fills as a sensitivity only |
| `moneytree.backtest.allocation` | Backtest | Monthly allocation engine with the same settlement model |
| `moneytree.strategies.swing`, `moneytree.strategies.allocation` | Production plane (deterministic) | Pre-registered rules; completed bars only |
| `moneytree.validation.study_v2` | Validation | Gates G1–G18, derived sizing, compounding-first selection, single lockbox access, manifest |
| `moneytree.research.e1_targets`, future discovery scans (CG-09) | Research | Descriptive studies and opportunity discovery over a liquidity-filtered universe; they propose pre-registrations and never trade |

Data flow: Yahoo daily OHLC/adjusted prices (research only, hashed) and live Robinhood quotes for slippage calibration → backtests → `evidence/` → owner. Once a strategy is approved, the desk planner (ADR-014) gets a deterministic ETF module that reuses the same rule code, so validated behaviour equals live behaviour (design goal 4). Its sizing (fraction × equity, floored to cents, capped by settled cash minus a buffer and by limits) is checked again by the guard.

## 9. Research and continuous improvement plane

- Research agents (Claude via API key) run on schedule in an isolated environment with read access to the data lake and the repository, and no production secrets. They produce: market/regime notes, candidate strategy specs, backtest runs, and proposals for retiring or adjusting strategies — always as a pull request with evidence.
- Separation of duties: research agent (author) → independent validator (`moneytree.validation` in CI on the lockbox) → independent code review (Codex/human) → owner approval in the command center → tagged release → controlled release steps R1–R3 for new strategies.
- Research never writes to production and cannot approve its own output.
- Optional: an LLM-written narrative for the daily summary is generated in the research plane from the day's published metrics; it is clearly labelled and has no effect on trading.

## 10. Owner experience

- **Daily summary** (after 16:30 ET): one screen — account value, day and total P&L, settled cash, open positions with max loss, actions taken, exceptions, strategy status, data/infra cost to date, and "no trades today because …" when applicable.
- **Notifications**: push (ntfy or Pushover, ADR-007) for material events (OX-04), each with a deep link; critical alerts also by email. Rate-limited and deduplicated so alerts stay meaningful.
- **Command center**: PWA served only over the owner's private network (Tailscale) with passkey login; no public endpoint except the signed kill-action endpoint.

## 11. Deployment and operations (ADR-008)

- Single small VM in a US-East region; Docker Compose; one container per component with read-only root filesystems, non-root users and an outbound firewall allowlist (broker, data vendor, notification and monitoring services).
- Secrets via the host's encrypted credential store (systemd-creds or sops + age); broker token mounted only into the executor container (and the read-only snapshot path for reconciler as needed).
- Release: CI builds image from a tag → owner approves deployment in GitHub's protected environment → host pulls and restarts with health checks → IQ checks run automatically → if IQ fails, previous image restored.
- Monitoring: internal watchdog + external dead-man heartbeat service; host metrics; daily cost report.
- Runbooks (Phase 9): broker outage (manual app fallback), token re-authorisation, unexpected assignment, host loss, restore from backup, kill-switch drill.

## 12. Security summary

Threat model (Phase 4 deliverable, reviewed in Phase 11) covers: credential theft (scoping, single-container exposure, rotation), prompt injection into research agents (no production authority, outputs are PRs reviewed by owner), supply-chain compromise (pinned lockfile, pip-audit, minimal dependencies, reviewed skills), command-center takeover (passkeys, private network, signed kill-only public endpoint), insider-like AI behaviour (cannot merge, deploy or approve), and data poisoning (quality checks, cross-source validation, freshness limits).

## 13. Technology stack

Python 3.13, uv (lockfile), pydantic, polars/pandas, DuckDB + Parquet, PostgreSQL, FastAPI + server-rendered HTML/HTMX PWA, Docker Compose, GitHub Actions; reference libraries QuantLib and vollib (test-only); statistics via statsmodels, arch, scikit-learn, skfolio, empyrical-reloaded. Exact pins in `SKILLS_INVENTORY.md` and `uv.lock`.
