# Origin (vendored third-party skill)
- Source: https://github.com/trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4/plugins/differential-review/skills/differential-review
- Pinned commit: 149d7b21f4067765b82e67029730b42d228ef4b4 (2026-11-12)
- Publisher: Trail of Bits. License: CC-BY-SA-4.0 (LICENSE in this directory). See "Local modifications" below, if any.
- Reviewed 2026-12-03: markdown/YAML/SVG only; no scripts, hooks or network calls. Eval harness (shell scripts) intentionally not vendored.
- See SKILLS_INVENTORY.md for selection rationale. Update only by re-review and re-pin.

## Local modifications (CC-BY-SA-4.0 §3(a)(1)(B): changes indicated)
- 2026-12-03: appended a clearly marked "MoneyTree local adaptation" section to SKILL.md because the upstream file delegates to an agent and two skills that are not installed here (dispatch would fail), and to define MoneyTree's high-risk paths. All other files remain byte-identical to the pinned commit.
