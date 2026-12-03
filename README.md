# MoneyTree

A personal, autonomous options trading platform built around one rule: **deterministic, independently enforced risk controls decide what can trade; AI only researches and proposes.**

> **Status:** foundation phase (no trading logic, no brokerage connection, no live trading). See `DEVELOPMENT_ROADMAP.md`.

| Document | Purpose |
|---|---|
| [PROJECT_CHARTER.md](PROJECT_CHARTER.md) | Purpose, scope, prohibited activities, open owner decisions |
| [REQUIREMENTS.md](REQUIREMENTS.md) | Requirements with IDs, including the non-negotiable guardrails |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Planes, components, order path, kill switch, deployment |
| [DECISION_LOG.md](DECISION_LOG.md) | Architecture decisions and review findings |
| [RISK_REGISTER.md](RISK_REGISTER.md) | Risks, mitigations, owner actions |
| [VALIDATION_PLAN.md](VALIDATION_PLAN.md) | IQ/OQ/PQ, strategy gates, controlled release |
| [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) | Phases, gates, owner touchpoints |
| [SKILLS_INVENTORY.md](SKILLS_INVENTORY.md) | Vetted skills, libraries, data vendors |
| [CODEX_REVIEW_GUIDE.md](CODEX_REVIEW_GUIDE.md) | How to review this repository independently |
| [CLAUDE.md](CLAUDE.md) / [AGENTS.md](AGENTS.md) | Rules for AI agents working here |

```bash
uv sync --group dev && uv run pytest && uv run lint-imports
```
