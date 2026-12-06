#!/usr/bin/env python3
"""Check a project roadmap against its size budget and flag stale entries.

Looks for ``docs/roadmap/README.md`` (folder form) or ``docs/ROADMAP.md``
(flat form). Does nothing in repos without either, so it is safe to wire
into global hooks on every machine. Standard library only; ``git`` is
optional (without it, the staleness check is skipped).

Checks
------
- File length, number of ``## Now`` / ``## Recently shipped`` /
  ``## Later`` entries, and lines per entry.
- Loose prose inside those sections (instructions belong in the header).
- Stale ``## Now`` entries: no line of the entry changed (``git blame``)
  for ``stale_days``.
- Items in ``docs/roadmap/backlog.md`` (the local stand-in for an issue
  tracker) waiting to be moved to the real tracker.

On a ``tier=lean`` machine (``$XDG_STATE_HOME/evangelist/ai-profile``)
both hooks spend fewer tokens: post-edit adds a one-line note instead of
blocking, and session-start prints one summary line.

Defaults can be overridden per repo by a comment anywhere in the roadmap::

    <!-- roadmap-limits: now=8 later=30 lines=250 stale_days=14 -->

Usage
-----
    check_roadmap.py --check [ROADMAP]     # print violations, exit 1 if any
    check_roadmap.py --hook post-edit      # Claude PostToolUse (stdin JSON)
    check_roadmap.py --hook session-start  # Claude SessionStart (stdin JSON)
    check_roadmap.py --self-test

Exit codes
----------
0  clean (or no roadmap), 1  ``--check`` found violations,
2  ``post-edit`` found violations (Claude Code feeds stderr back to Claude).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

ROADMAP_PATHS = ("docs/roadmap/README.md", "docs/ROADMAP.md")
BACKLOG_PATH = "docs/roadmap/backlog.md"
DEFAULTS = {
    "lines": 250,
    "now": 8,
    "shipped": 10,
    "later": 30,
    "now_entry_lines": 6,
    "shipped_entry_lines": 4,
    "later_entry_lines": 3,
    "stale_days": 14,
}
SECTIONS = {"Now": "now", "Recently shipped": "shipped", "Later": "later"}
LIMITS_RE = re.compile(r"<!--\s*roadmap-limits:(.*?)-->", re.S)
PRUNE_HINT = """\
How to prune: concrete bugs/tasks go to the issue tracker (or
docs/roadmap/backlog.md when no tracker is reachable from this machine),
spec-specific deferrals into the spec's deferred section, shipped or obsolete
entries are deleted, and entries are shortened by rewriting, not appending."""


@dataclass
class Entry:
    title: str
    start: int  # 1-based line number
    end: int


@dataclass
class Section:
    key: str
    entries: list[Entry] = field(default_factory=list)
    prose_lines: list[int] = field(default_factory=list)


def read_limits(text: str) -> dict[str, int]:
    limits = dict(DEFAULTS)
    if m := LIMITS_RE.search(text):
        for pair in m.group(1).split():
            key, _, value = pair.partition("=")
            if key in limits and value.isdigit():
                limits[key] = int(value)
    return limits


def strip_comments(lines: list[str]) -> list[str]:
    """Drop HTML comments (templates' guidance), keeping text around them."""
    out, inside = [], False
    for line in lines:
        kept = ""
        while line:
            if inside:
                end = line.find("-->")
                line, inside = ("", True) if end < 0 else (line[end + 3 :], False)
                continue
            start = line.find("<!--")
            if start < 0:
                kept += line
                break
            kept, line, inside = kept + line[:start], line[start + 4 :], True
        out.append(kept if kept.strip() else "")
    return out


def parse(text: str) -> dict[str, Section]:
    sections: dict[str, Section] = {}
    current: Section | None = None
    for no, line in enumerate(strip_comments(text.splitlines()), 1):
        if line.startswith("## "):
            key = SECTIONS.get(line[3:].strip())
            current = sections.setdefault(key, Section(key)) if key else None
            continue
        if current is None or not line.strip():
            continue
        if line.startswith("- "):
            title = re.sub(r"[*`]", "", line[2:]).strip()[:70]
            current.entries.append(Entry(title, no, no))
        elif line[0].isspace() and current.entries:
            current.entries[-1].end = no
        else:
            current.prose_lines.append(no)
    return sections


def size_violations(text: str, limits: dict[str, int]) -> list[str]:
    out = []
    n_lines = len(text.splitlines())
    if n_lines > limits["lines"]:
        out.append(f"file is {n_lines} lines (limit {limits['lines']})")
    sections = parse(text)
    for name, key in SECTIONS.items():
        if (sec := sections.get(key)) is None:
            continue
        if len(sec.entries) > limits[key]:
            out.append(f"## {name}: {len(sec.entries)} entries (limit {limits[key]})")
        cap = limits[f"{key}_entry_lines"]
        for e in sec.entries:
            if (n := e.end - e.start + 1) > cap:
                out.append(f"## {name}: line {e.start} entry is {n} lines (limit {cap}): {e.title}")
        if sec.prose_lines:
            lines = ", ".join(map(str, sec.prose_lines[:5]))
            out.append(f"## {name}: loose prose at line(s) {lines}; only entries go in sections")
    return out


def last_touched(path: Path, entry: Entry) -> int | None:
    """Newest author time among the entry's lines, or None without git."""
    try:
        res = subprocess.run(
            ["git", "blame", "--porcelain", "-L", f"{entry.start},{entry.end}", "--", path.name],
            cwd=path.parent,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    times = [int(line.split()[1]) for line in res.stdout.splitlines() if line.startswith("author-time ")]
    return max(times) if times else None


def stale_entries(path: Path, text: str, limits: dict[str, int]) -> list[str]:
    if (sec := parse(text).get("now")) is None:
        return []
    out = []
    for e in sec.entries:
        if (touched := last_touched(path, e)) is None:
            continue
        if (days := int((time.time() - touched) // 86400)) >= limits["stale_days"]:
            out.append(f"line {e.start}, untouched {days} days: {e.title}")
    return out


def machine_tier() -> str:
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    profile = Path(state) / "evangelist" / "ai-profile"
    if not profile.is_file():
        return "standard"
    tier = "standard"  # last tier= wins, as in convert/instructions.py
    for line in profile.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.split("#", 1)[0].partition("=")
        if sep and key.strip() == "tier":
            tier = value.strip()
    return tier


def find_roadmap(root: Path) -> Path | None:
    return next((root / p for p in ROADMAP_PATHS if (root / p).is_file()), None)


def repo_root(cwd: Path) -> Path:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return cwd
    return Path(res.stdout.strip()) if res.returncode == 0 else cwd


def backlog_count(root: Path) -> int:
    path = root / BACKLOG_PATH
    if not path.is_file():
        return 0
    return sum(line.startswith("## ") for line in path.read_text(encoding="utf-8").splitlines())


def jira_project(root: Path) -> bool:
    """A project on the Jira doc schema has no roadmap hooks, even with a legacy roadmap."""
    return any(
        (root / name).is_file() and "Doc schema: jira" in (root / name).read_text(encoding="utf-8")
        for name in ("CLAUDE.md", "AGENTS.md", ".github/copilot-instructions.md")
    )


def is_roadmap(file_path: str) -> bool:
    return any(file_path.replace("\\", "/").endswith("/" + p) for p in ROADMAP_PATHS)


def hook_post_edit(payload: dict) -> int:
    file_path = payload.get("tool_input", {}).get("file_path", "")  # absent for non-file tools
    if not is_roadmap(file_path) or not Path(file_path).is_file():
        return 0
    root = repo_root(Path(file_path).parent)
    roadmap = find_roadmap(root)
    # only the project's own roadmap, not a same-named example or template elsewhere
    if roadmap is None or roadmap.resolve() != Path(file_path).resolve() or jira_project(root):
        return 0
    text = Path(file_path).read_text(encoding="utf-8")
    if not (problems := size_violations(text, read_limits(text))):
        return 0
    if machine_tier() == "lean":
        note = f"Roadmap over budget ({len(problems)} issues); prune in a dedicated cleanup, not now."
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))
        return 0
    print(f"Roadmap {file_path} is over its budget. Prune it in this same change:", file=sys.stderr)
    print("\n".join(f"- {p}" for p in problems), file=sys.stderr)
    print(PRUNE_HINT, file=sys.stderr)
    return 2


def hook_session_start(payload: dict) -> int:
    root = repo_root(Path(payload.get("cwd") or "."))  # cwd is optional in the hook payload
    if (path := find_roadmap(root)) is None or jira_project(root):
        return 0
    text = path.read_text(encoding="utf-8")
    limits = read_limits(text)
    if machine_tier() == "lean":
        return session_start_lean(root, path, text, limits)
    notes = []
    if stale := stale_entries(path, text, limits):
        notes.append(f"Stale `## Now` entries in {path.relative_to(root)} (≥ {limits['stale_days']} days):")
        notes += [f"- {s}" for s in stale]
        notes.append(
            "Mention these to the user once, early, and ask whether to move each to Later, "
            "the tracker, or the shared waiting entry. Do not move them unasked."
        )
    if problems := size_violations(text, limits):
        long = sum(" entry is " in p for p in problems)
        brief = [p for p in problems if " entry is " not in p]
        brief += [f"{long} entries over their line limit"] if long else []
        notes.append(f"Roadmap over budget: {'; '.join(brief)}. Prune on the next roadmap edit.")
    if n := backlog_count(root):
        notes.append(
            f"{n} item(s) in {BACKLOG_PATH} wait for transfer to the issue tracker; "
            "offer to move them if this machine has tracker access."
        )
    if notes:
        print("\n".join(notes))
    return 0


def session_start_lean(root: Path, path: Path, text: str, limits: dict[str, int]) -> int:
    counts = [
        (len(stale_entries(path, text, limits)), "stale Now entries"),
        (len(size_violations(text, limits)), "budget issues"),
        (backlog_count(root), "backlog items to move to the tracker"),
    ]
    if found := [f"{n} {what}" for n, what in counts if n]:
        print(f"Roadmap: {', '.join(found)} (details: check_roadmap.py --check). Mention once; don't act unasked.")
    return 0


def check(path_arg: str | None) -> int:
    path = Path(path_arg) if path_arg else find_roadmap(repo_root(Path.cwd()))
    if path is None or not path.is_file():
        return 0
    text = path.read_text(encoding="utf-8")
    limits = read_limits(text)
    problems = size_violations(text, limits)
    for p in problems:
        print(f"{path}: {p}")
    for s in stale_entries(path, text, limits):
        print(f"{path}: stale ## Now entry, {s}")  # informational, doesn't fail
    return 1 if problems else 0


SAMPLE = """\
# Roadmap

<!-- roadmap-limits: now=1 later=2 -->

## Now

- **A.** one
- **B.** two
  continued

## Recently shipped

<!-- guidance
spanning lines -->
- **C.** shipped

## Later

Append silently.

- **D.** idea
- **E.** idea
- **F.** idea that
  wraps over
  three lines
"""


def self_test() -> int:
    limits = read_limits(SAMPLE)
    assert limits["now"] == 1 and limits["later"] == 2 and limits["lines"] == 250
    secs = parse(SAMPLE)
    assert [e.title for e in secs["now"].entries] == ["A. one", "B. two"]
    assert secs["now"].entries[1].end - secs["now"].entries[1].start == 1
    assert [e.title for e in secs["shipped"].entries] == ["C. shipped"]
    assert not secs["shipped"].prose_lines, "comments must not count as prose"
    problems = size_violations(SAMPLE, limits)
    assert any("## Now: 2 entries" in p for p in problems)
    assert any("## Later: 3 entries" in p for p in problems)
    assert not any("Later: line" in p for p in problems)  # 3 lines is within the default
    assert any("loose prose" in p and "## Later" in p for p in problems)
    assert any("3 lines (limit 2)" in p for p in size_violations(SAMPLE, dict(limits, later_entry_lines=2)))
    relaxed = dict(DEFAULTS, now=5, later=5)
    assert [p for p in size_violations(SAMPLE, relaxed) if "loose prose" not in p] == []
    assert is_roadmap("/x/docs/roadmap/README.md") and not is_roadmap("/x/README.md")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        assert find_roadmap(root) is None and backlog_count(root) == 0
        (root / "docs/roadmap").mkdir(parents=True)
        (root / BACKLOG_PATH).write_text("# Backlog\n\n## one\n\n## two\n", encoding="utf-8")
        assert backlog_count(root) == 2
        (root / ROADMAP_PATHS[0]).write_text(SAMPLE, encoding="utf-8")
        assert find_roadmap(root) == root / ROADMAP_PATHS[0]
        assert stale_entries(root / ROADMAP_PATHS[0], SAMPLE, limits) == []  # not a git repo
        assert not jira_project(root)
        (root / ".github").mkdir()
        (root / ".github/copilot-instructions.md").write_text("Doc schema: jira\n", encoding="utf-8")
        assert jira_project(root)
        assert hook_session_start({"cwd": tmp}) == 0
    print("self-test passed")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", nargs="?", const="", metavar="ROADMAP")
    group.add_argument("--hook", choices=("post-edit", "session-start"))
    group.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if args.hook:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        return hook_post_edit(payload) if args.hook == "post-edit" else hook_session_start(payload)
    return check(args.check or None)


if __name__ == "__main__":
    sys.exit(main())
