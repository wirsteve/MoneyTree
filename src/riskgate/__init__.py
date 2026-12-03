"""Independent deterministic pre-trade risk and compliance gate.

Deliberately a separate top-level package: it must not import moneytree strategies, research, backtest
or execution code, so a defect or compromise there cannot weaken the gate. It may import only
moneytree.common types. It can only reject or reduce risk, never create orders.
Limits are loaded from an owner-approved, checksummed file (see REQUIREMENTS.md §3 and ARCHITECTURE.md §6).
"""
