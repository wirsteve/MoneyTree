"""Claude Code PreToolUse hook: every MCP tool call passes through riskgate.guard.decide.

Exit 0 = allow, exit 2 = block (the reason is shown to Claude). Fails closed: any error while
checking a Robinhood tool blocks it. Standard library only, so it runs with any python3 >= 3.11.
Wire it with `... || exit 2` so a missing interpreter also blocks (Claude Code only blocks on exit 2).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess  # nosec B404
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from riskgate.guard import ET, Context, decide  # noqa: E402
from riskgate.limits import load_limits  # noqa: E402

DESK = REPO / "trading-desk"
LOG = DESK / "logs" / "guard.jsonl"
DUPLICATE_WINDOW = timedelta(minutes=5)
# Cloud desk runs start from a fresh clone, so the guard history of earlier runs lives on a git branch
# (ADR-014). Only the desk environment sets MONEYTREE_DESK=1; a session cannot change the hook's env.
STATE_BRANCH = os.environ.get("MONEYTREE_DESK_STATE_BRANCH", "desk-state")
STATE_DIR = "trading-desk/logs"
GIT_TIMEOUT = 20
# Opening orders need these to match origin/main, which only the owner merges (SR-03).
GUARDED_PATHS = ("src/riskgate", "trading-desk/limits.toml", ".claude/settings.json")


def guard_matches_main() -> bool:
    """True if the guard code, limits and settings in the working tree equal origin/main.

    Runs git with a fixed argument list and no shell.
    """
    git = shutil.which("git")
    if git is None:
        return False
    result = subprocess.run(  # noqa: S603  # nosec B603
        [git, "-C", str(REPO), "diff", "--quiet", "origin/main", "--", *GUARDED_PATHS],
        capture_output=True,
        timeout=10,
        check=False,
    )
    return result.returncode == 0


def _git(*args: str, stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    """Run git in the repo with a fixed argument list and no shell."""
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git not found")
    return subprocess.run(  # noqa: S603  # nosec B603
        [git, "-C", str(REPO), *args], input=stdin, capture_output=True, timeout=GIT_TIMEOUT, check=False
    )


def _parse(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for line in text.splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def _records() -> list[dict[str, Any]]:
    return _parse(LOG.read_text()) if LOG.exists() else []


def fetch_state() -> str | None:
    """Fetch the desk-state branch. Returns its commit, '' if it does not exist yet, None on error."""
    result = _git("fetch", "--quiet", "origin", f"+refs/heads/{STATE_BRANCH}:refs/moneytree/desk-state")
    if result.returncode != 0:
        return "" if b"couldn't find remote ref" in result.stderr else None
    rev = _git("rev-parse", "--verify", "refs/moneytree/desk-state")
    return rev.stdout.decode().strip() if rev.returncode == 0 else None


def remote_records() -> tuple[list[dict[str, Any]], bool]:
    """Guard records published by earlier desk runs, and whether they could be read (fail closed)."""
    try:
        commit = fetch_state()
        if commit is None:
            return [], False
        if not commit:
            return [], True
        shown = _git("show", f"{commit}:{STATE_DIR}/guard.jsonl")
        return (_parse(shown.stdout.decode()) if shown.returncode == 0 else []), True
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return [], False


def merge_records(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Union of record lists, de-duplicated and ordered by timestamp."""
    seen: dict[str, dict[str, Any]] = {}
    for group in groups:
        for rec in group:
            seen.setdefault(json.dumps(rec, sort_keys=True, default=str), rec)
    return sorted(seen.values(), key=lambda r: str(r.get("ts", "")))


def redact(value: Any) -> Any:
    """Mask account identifiers before anything is written to disk (CLAUDE.md rule 2)."""
    if isinstance(value, dict):
        return {k: "***" if "account" in str(k).lower() else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def opens_today(records: list[dict[str, Any]], now: datetime) -> int:
    """Opening orders the guard allowed today (ET). Counts attempts, not fills: conservative."""
    today = now.astimezone(ET).date().isoformat()
    return sum(1 for r in records if r.get("allow") and r.get("kind") == "open" and r.get("date_et") == today)


def is_duplicate(records: list[dict[str, Any]], tool: str, tool_input: Any, now: datetime) -> bool:
    """True if the same order (same tool, same input) was allowed within DUPLICATE_WINDOW (GR-13)."""
    for r in records:
        if not (r.get("allow") and r.get("tool") == tool and r.get("input") == redact(tool_input)):
            continue
        try:
            when = datetime.fromisoformat(str(r.get("ts")))
        except ValueError:
            continue
        if now - when < DUPLICATE_WINDOW:
            return True
    return False


def _mktree(entries: list[tuple[str, str, str]]) -> str:
    """Write a git tree from (mode, sha, name) entries; returns its sha."""
    kinds = {"040000": "tree", "100644": "blob"}
    lines = "".join(f"{mode} {kinds[mode]} {sha}\t{name}\n" for mode, sha, name in entries)
    out = _git("mktree", stdin=lines.encode())
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode())
    return out.stdout.decode().strip()


def _blob(data: bytes) -> str:
    out = _git("hash-object", "-w", "--stdin", stdin=data)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode())
    return out.stdout.decode().strip()


def publish() -> int:
    """Push this run's desk logs to the desk-state branch without touching the working tree (ADR-014).

    guard.jsonl is merged with what earlier runs published; other log files from this run replace
    same-named remote files. Returns 0 on success, 1 on failure (the next run then fails closed).
    """
    parent = fetch_state()
    if parent is None:
        print("desk-state: cannot read the remote branch; not publishing", file=sys.stderr)
        return 1
    files: dict[str, bytes] = {}
    if parent:
        listing = _git("ls-tree", "--name-only", f"{parent}:{STATE_DIR}")
        for name in listing.stdout.decode().split():
            files[name] = _git("show", f"{parent}:{STATE_DIR}/{name}").stdout
    remote = _parse(files.get("guard.jsonl", b"").decode())
    for path in sorted(LOG.parent.glob("*")) if LOG.parent.exists() else []:
        if path.is_file() and path.name != ".gitkeep":
            files[path.name] = path.read_bytes()
    merged = merge_records(remote, _records())
    files["guard.jsonl"] = "".join(json.dumps(r, default=str) + "\n" for r in merged).encode()
    logs = _mktree([("100644", _blob(data), name) for name, data in sorted(files.items())])
    desk = _mktree([("040000", logs, "logs")])
    root = _mktree([("040000", desk, "trading-desk")])
    env = {**os.environ, "GIT_AUTHOR_NAME": "MoneyTree desk", "GIT_AUTHOR_EMAIL": "desk@moneytree.invalid"}
    env |= {"GIT_COMMITTER_NAME": env["GIT_AUTHOR_NAME"], "GIT_COMMITTER_EMAIL": env["GIT_AUTHOR_EMAIL"]}
    args = ["commit-tree", root, "-m", f"desk logs {datetime.now(UTC).isoformat()}"]
    if parent:
        args += ["-p", parent]
    git = shutil.which("git") or "git"
    commit = subprocess.run(  # noqa: S603  # nosec B603
        [git, "-C", str(REPO), *args], capture_output=True, timeout=GIT_TIMEOUT, check=False, env=env
    )
    if commit.returncode != 0:
        print(commit.stderr.decode(), file=sys.stderr)
        return 1
    sha = commit.stdout.decode().strip()
    pushed = _git("push", "--quiet", "origin", f"{sha}:refs/heads/{STATE_BRANCH}")
    if pushed.returncode != 0:
        print("desk-state push failed: " + pushed.stderr.decode(), file=sys.stderr)
        return 1
    print(f"desk-state: published {len(merged)} guard records at {sha[:12]}")
    return 0


def main() -> int:
    tool_name = ""
    try:
        event = json.load(sys.stdin)
        tool_name = str(event.get("tool_name", ""))
        tool_input = event.get("tool_input") or {}
        now = datetime.now(UTC)
        desk_mode = os.environ.get("MONEYTREE_DESK") == "1"
        records = _records()
        state_known = True
        if desk_mode and "robinhood" in tool_name.lower() and "__place_" in tool_name:
            remote, state_known = remote_records()
            records = merge_records(remote, records)
        ctx = Context(
            limits=load_limits(DESK / "limits.toml"),
            now=now,
            opens_today=opens_today(records, now),
            halted=(DESK / "KILL").exists(),
            duplicate=is_duplicate(records, tool_name, tool_input, now),
            guard_verified=guard_matches_main(),
            desk_mode=desk_mode,
            state_known=state_known,
        )
        d = decide(tool_name, tool_input, ctx)
        if d.kind != "other":
            LOG.parent.mkdir(parents=True, exist_ok=True)
            with LOG.open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "ts": now.isoformat(),
                            "date_et": now.astimezone(ET).date().isoformat(),
                            "tool": tool_name,
                            "input": redact(tool_input),
                            "allow": d.allow,
                            "kind": d.kind,
                            "reasons": d.reasons,
                        },
                        default=str,
                    )
                    + "\n"
                )
        if d.allow:
            return 0
        print("MoneyTree guard blocked this call: " + "; ".join(d.reasons), file=sys.stderr)
        return 2
    except Exception as exc:  # fail closed for anything touching Robinhood
        if "robinhood" in tool_name.lower() or not tool_name:
            print(f"MoneyTree guard error, blocking for safety: {exc!r}", file=sys.stderr)
            return 2
        return 0


if __name__ == "__main__":
    sys.exit(publish() if sys.argv[1:] == ["--publish"] else main())
