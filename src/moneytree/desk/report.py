"""Markdown section appended to trading-desk/logs/YYYY-MM-DD.md for each plan (OX-03)."""

from __future__ import annotations

from moneytree.common.snapshot import Snapshot
from moneytree.desk.plan import Plan
from moneytree.positions.exits import ET, mark


def render(plan: Plan, snap: Snapshot) -> str:
    t = plan.generated_at.astimezone(ET).strftime("%H:%M ET")
    lines = [f"\n## Plan {t}", "", f"Free settled cash: ${snap.free_settled_cash}", ""]
    if snap.positions:
        lines += ["| Position | Qty | Cost/credit | Mark |", "|---|---|---|---|"]
        for p in snap.positions:
            q = p.quote
            lines.append(
                f"| {p.direction} {q.symbol} {q.strike}{q.option_type[0].upper()} {q.expiration} "
                f"| {p.quantity} | {p.avg_price} | {mark(p) or 'n/a'} |"
            )
        lines.append("")
    for title, rows in (("Cancels", plan.cancels), ("Closes", plan.closes), ("Opens", plan.opens)):
        lines.append(f"**{title}:** " + ("none" if not rows else ""))
        lines += [f"- {r}" for r in rows]
    if plan.notes:
        lines += ["", "Notes:"] + [f"- {n}" for n in plan.notes]
    if plan.exceptions:
        lines += ["", "**Owner attention:**"] + [f"- {x}" for x in plan.exceptions]
    return "\n".join(lines) + "\n"
