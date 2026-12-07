#!/usr/bin/env python3
"""Find and distill Codex / Claude Code sessions for cross-agent handoff.

Subcommands
-----------
find    List recent sessions of a tool for the current repo; limit-hit first.
digest  Render one session as a compact Markdown digest, including its subagents
        (status, last report, cwd) and the notes / logs / scratch dirs it wrote to.
detect  Print which agent runs this process: ``claude``, ``codex`` or ``unknown``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

CODEX_LIMIT_CODE = "usage_limit_exceeded"
CLAUDE_LIMIT_ERROR = "rate_limit"
NEAR_LIMIT_PERCENT = 95.0
TOOL_OUTPUT_CHARS = 1500
TOOL_INPUT_CHARS = 800
LAST_TOOL_CALLS = 5
SUBAGENT_REPORT_CHARS = 400
NOTE_DIRS_SHOWN = 12

CODEX_INJECTED_PREFIXES = (
    "# AGENTS.md instructions",
    "<environment_context>",
    "<skills_instructions>",
    "<multi_agent_",
    "<permissions instructions>",
    "<user_instructions>",
    "<collaboration_mode>",
    "<image name=",
    "</image>",
)
CLAUDE_NOISE_PREFIXES = (
    "<task-notification>",
    "Another Claude session sent a message",
    "<local-command-stdout>",
    "<local-command-stderr>",
    "<local-command-caveat>",
    "Caveat: The messages below were generated",
    "[Request interrupted by user",
)
CLAUDE_EDIT_TOOLS = {"Edit": "edit", "MultiEdit": "edit", "NotebookEdit": "edit", "Write": "write"}

SYSTEM_REMINDER_RE = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)
COMMAND_NAME_RE = re.compile(r"<command-name>(.*?)</command-name>", re.DOTALL)
COMMAND_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
PATCH_FILE_RE = re.compile(r"\*\*\* (Update|Add|Delete) File: ([^\s\\\"']+)")
DOC_PATH_RE = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)*docs/[\w./-]+\.(?:md|html)|[\w./-]+-handoff\.md)")
# Orchestrator ledgers, subagent briefs/reports, check logs and scratch files: the
# working memory a multi-agent run leaves outside git and outside the transcript.
NOTE_PATH_RE = re.compile(r"(?<![\w.-])((?:~|/)?[\w.~-]*(?:/[\w.-]+)*/[\w.-]+\.(?:md|log|txt|diff|patch|json))")
NOTE_MARKERS = (".superpowers/", "scratchpad/", "/sdd/", "progress", "ledger", "notes", "report", "brief", "review")
NOTE_SKIP = ("/plugins/", "/skills/", "/.codex/", "/node_modules/")  # tool-owned prompt templates, not run notes


@dataclass
class Message:
    role: str  # "user" | "assistant"
    text: str
    final: bool = False


@dataclass
class ToolCall:
    call_id: str
    name: str
    input: str
    output: str = ""


@dataclass
class Session:
    tool: str
    id: str
    path: str
    cwd: str
    title: str = ""
    started: str = ""
    last_active: str = ""
    messages: list[Message] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    limit_hit: bool = False
    limit_text: str | None = None
    near_limit: bool = False
    interactive: bool = True  # False for subagents, guardian reviews, SDK / headless runs
    parent_id: str = ""  # set on subagent sessions
    agent_name: str = ""  # subagent nickname / path (Codex) or description (Claude)
    status: str = ""  # subagents: "done" | "limit" | "running/cut off"
    last_report: str = ""  # subagents: their last message back to the parent
    same_repo: bool = True  # False only for sessions surfaced by ``find --anywhere`` from other repos

    @property
    def user_msgs(self) -> list[str]:
        return [m.text for m in self.messages if m.role == "user"]


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def iter_records(path: Path) -> Iterator[dict[str, Any]]:
    """Yield JSON records, skipping malformed lines (e.g. a line mid-write)."""
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                yield record


def local_time(ts: str) -> str:
    """ISO-8601 UTC timestamp → local wall time with its offset, e.g. ``2026-10-16 21:10 (UTC+03:00)``."""
    if not ts:
        return ""
    try:
        dt = datetime.fromisoformat(ts).astimezone()
    except ValueError:
        return ts
    offset = dt.strftime("%z")
    return f"{dt:%Y-%m-%d %H:%M} (UTC{offset[:3]}:{offset[3:]})"


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"… [+{len(text) - limit} chars]"


def _first_line(msgs: list[str]) -> str:
    return msgs[0].splitlines()[0][:80] if msgs else ""


def _record_patch_files(files: dict[str, str], text: str) -> None:
    ops = {"Update": "edit", "Add": "add", "Delete": "delete"}
    for op, file_path in PATCH_FILE_RE.findall(text):
        files[file_path] = ops[op]


# ---------------------------------------------------------------- Codex


def _codex_titles() -> dict[str, str]:
    index = codex_home() / "session_index.jsonl"
    if not index.exists():
        return {}
    return {r["id"]: r["thread_name"] for r in iter_records(index) if "id" in r and "thread_name" in r}


def _codex_user_text(content: list[dict[str, Any]]) -> str:
    parts = []
    for item in content:
        if item.get("type") == "input_image":
            parts.append("[image]")
            continue
        text = item.get("text", "")
        if not text.strip() or text.lstrip().startswith(CODEX_INJECTED_PREFIXES):
            continue
        parts.append(text.strip())
    return "\n".join(parts)


def _codex_output_text(output: Any) -> str:
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        return "\n".join(item.get("text", "") for item in output if isinstance(item, dict))
    return json.dumps(output)


def parse_codex(path: Path, titles: dict[str, str] | None = None) -> Session:
    session = Session(tool="codex", id="", path=str(path), cwd="")
    calls: dict[str, ToolCall] = {}
    last_activity = -1
    limit_at = -1
    for i, rec in enumerate(iter_records(path)):
        session.last_active = rec.get("timestamp", session.last_active)
        payload = rec.get("payload")
        if not isinstance(payload, dict):
            continue
        rtype, ptype = rec.get("type"), payload.get("type")
        if rtype == "session_meta":
            session.id = payload.get("id", "")
            session.cwd = payload.get("cwd", "")
            session.started = payload.get("timestamp", rec.get("timestamp", ""))
            session.interactive = "parent_thread_id" not in payload and payload.get("thread_source", "user") == "user"
            if payload.get("thread_source") == "subagent":
                session.parent_id = payload.get("parent_thread_id", "")
                session.agent_name = " ".join(filter(None, (payload.get("agent_nickname"), payload.get("agent_path"))))
        elif rtype == "response_item" and ptype == "message":
            role = payload.get("role")
            content = payload.get("content") or []
            if role == "user":
                if text := _codex_user_text(content):
                    session.messages.append(Message("user", text))
                    last_activity = i
            elif role == "assistant":
                text = "\n".join(c.get("text", "") for c in content if c.get("type") == "output_text").strip()
                if text:
                    session.messages.append(Message("assistant", text, final=payload.get("phase") == "final_answer"))
                    last_activity = i
        elif rtype == "response_item" and ptype in ("custom_tool_call", "function_call"):
            raw = payload.get("input") if ptype == "custom_tool_call" else payload.get("arguments")
            call = ToolCall(
                payload.get("call_id", ""), payload.get("name", "?"), raw if isinstance(raw, str) else json.dumps(raw)
            )
            calls[call.call_id] = call
            session.tool_calls.append(call)
            _record_patch_files(session.files, call.input)
            last_activity = i
        elif rtype == "response_item" and ptype in ("custom_tool_call_output", "function_call_output"):
            if (call_id := payload.get("call_id")) in calls:
                calls[call_id].output = _codex_output_text(payload.get("output"))
        elif rtype == "event_msg" and ptype == "task_started":
            session.status = "running/cut off"
        elif rtype == "event_msg" and ptype == "task_complete":
            error = payload.get("error")
            session.status = "done"
            if isinstance(error, dict) and error.get("codex_error_info") == CODEX_LIMIT_CODE:
                limit_at = i
                session.limit_text = error.get("message")
                session.status = "limit"
            elif isinstance(report := payload.get("last_agent_message"), str):
                session.last_report = report
        elif rtype == "event_msg" and ptype == "token_count":
            limits = payload.get("rate_limits")
            if isinstance(limits, dict):
                used = (limits.get("primary") or {}).get("used_percent") or 0.0
                session.near_limit = used >= NEAR_LIMIT_PERCENT or limits.get("rate_limit_reached_type") is not None
    session.limit_hit = limit_at > last_activity
    if titles is None:
        titles = _codex_titles()
    session.title = titles.get(session.id) or _first_line(session.user_msgs)
    return session


def _codex_peek_cwd(path: Path) -> str:
    for rec in iter_records(path):
        if rec.get("type") == "session_meta":
            return str(rec["payload"].get("cwd", ""))
        break
    return ""


def codex_session_files(days: float) -> list[Path]:
    root = codex_home() / "sessions"
    if not root.exists():
        return []
    cutoff = time.time() - days * 86400
    return [p for p in root.rglob("rollout-*.jsonl") if p.stat().st_mtime >= cutoff]


# ---------------------------------------------------------------- Claude


def _claude_user_text(text: str) -> str:
    text = SYSTEM_REMINDER_RE.sub("", text).strip()
    if not text or text.startswith(CLAUDE_NOISE_PREFIXES):
        return ""
    if name := COMMAND_NAME_RE.search(text):
        args = COMMAND_ARGS_RE.search(text)
        return f"{name.group(1).strip()} {args.group(1).strip() if args else ''}".strip()
    if text.startswith("<command-message>"):
        return ""
    return text


def _tool_result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def parse_claude(path: Path) -> Session:
    session = Session(tool="claude", id=path.stem, path=str(path), cwd="")
    calls: dict[str, ToolCall] = {}
    last_activity = -1
    limit_at = -1
    for i, rec in enumerate(iter_records(path)):
        rtype = rec.get("type")
        if rtype == "ai-title" and rec.get("aiTitle"):
            session.title = rec["aiTitle"]
            continue
        if rtype not in ("user", "assistant") or rec.get("isMeta"):
            continue
        session.cwd = session.cwd or rec.get("cwd", "")
        session.id = rec.get("sessionId", session.id)
        session.started = session.started or rec.get("timestamp", "")
        if str(rec.get("entrypoint", "")).startswith("sdk-") or rec.get("isSidechain"):
            session.interactive = False
        session.last_active = rec.get("timestamp", session.last_active)
        content = (rec.get("message") or {}).get("content")
        if rtype == "assistant" and rec.get("isApiErrorMessage"):
            if rec.get("error") == CLAUDE_LIMIT_ERROR:
                limit_at = i
                session.limit_text = _tool_result_text(content)
            continue
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        for block in blocks:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text" and rtype == "user":
                if text := _claude_user_text(block.get("text", "")):
                    session.messages.append(Message("user", text))
                    last_activity = i
            elif btype == "text" and (text := block.get("text", "").strip()):
                session.messages.append(Message("assistant", text, final=True))
                last_activity = i
            elif btype == "tool_use":
                tool_input = block.get("input")
                if not isinstance(tool_input, dict):
                    tool_input = {}
                call = ToolCall(block.get("id", ""), block.get("name", "?"), json.dumps(tool_input, ensure_ascii=False))
                calls[call.call_id] = call
                session.tool_calls.append(call)
                if (op := CLAUDE_EDIT_TOOLS.get(call.name)) and "file_path" in tool_input:
                    session.files[tool_input["file_path"]] = op
                last_activity = i
            elif btype == "tool_result" and (call_id := block.get("tool_use_id")) in calls:
                calls[call_id].output = _tool_result_text(block.get("content"))
    session.limit_hit = limit_at > last_activity
    session.title = session.title or _first_line(session.user_msgs)
    if path.parent.name == "subagents":
        _claude_subagent_meta(session, path)
    return session


def _claude_subagent_meta(session: Session, path: Path) -> None:
    """``<project>/<parent-id>/subagents/agent-<id>.jsonl`` plus its ``.meta.json`` sidecar."""
    session.parent_id = path.parent.parent.name
    session.id = path.stem
    meta_path = path.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    session.agent_name = " ".join(filter(None, (meta.get("agentType"), meta.get("description"))))
    finished = meta.get("finished")
    session.status = "limit" if session.limit_hit else "done" if finished else "running/cut off"
    if finished is None and not session.limit_hit:
        session.status = "unknown (no meta)"
    finals = [m.text for m in session.messages if m.role == "assistant"]
    session.last_report = finals[-1] if finals else ""


def _claude_peek_cwd(path: Path) -> str:
    for rec in iter_records(path):
        if cwd := rec.get("cwd"):
            return str(cwd)
    return ""


def claude_session_files(days: float) -> list[Path]:
    root = claude_home() / "projects"
    if not root.exists():
        return []
    cutoff = time.time() - days * 86400
    return [p for p in root.glob("*/*.jsonl") if p.stat().st_mtime >= cutoff]


# ---------------------------------------------------------------- find


def repo_root(path: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", path, "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return os.path.realpath(path)
    return out.stdout.strip()


def cwd_matches(session_cwd: str, root: str) -> bool:
    """Same repo: the session ran at the repo root, in a subdir, or in a worktree under it."""
    if not session_cwd:
        return False
    session_cwd = os.path.realpath(session_cwd)
    return session_cwd == root or session_cwd.startswith(root.rstrip(os.sep) + os.sep)


def find_sessions(
    tool: str, cwd: str, days: float, include_all: bool = False, anywhere: bool = False
) -> list[Session]:
    """Interactive sessions, one per id (a resumed thread spans files).

    Limit-hit first, then sessions of this repo, then newest. Without ``anywhere`` only this repo's
    sessions are returned; with it, other repos' sessions follow, flagged ``same_repo=False``.
    """
    root = repo_root(cwd)
    sessions: list[Session] = []
    if tool in ("codex", "any"):
        titles = _codex_titles()
        sessions += [
            parse_codex(p, titles)
            for p in codex_session_files(days)
            if anywhere or cwd_matches(_codex_peek_cwd(p), root)
        ]
    if tool in ("claude", "any"):
        sessions += [
            parse_claude(p) for p in claude_session_files(days) if anywhere or cwd_matches(_claude_peek_cwd(p), root)
        ]
    for s in sessions:
        s.same_repo = cwd_matches(s.cwd, root)
    latest: dict[tuple[str, str], Session] = {}
    for s in sessions:
        if not (s.interactive or include_all):
            continue
        key = (s.tool, s.id)
        if key not in latest or s.last_active > latest[key].last_active:
            latest[key] = s
    return sorted(latest.values(), key=lambda s: (s.limit_hit, s.same_repo, s.last_active), reverse=True)


def summary(s: Session) -> dict[str, Any]:
    last_user = s.user_msgs[-1] if s.user_msgs else ""
    return {
        "tool": s.tool,
        "id": s.id,
        "path": s.path,
        "cwd": s.cwd,
        "cwd_exists": os.path.isdir(s.cwd),
        "same_repo": s.same_repo,
        "title": s.title,
        "last_active": s.last_active,
        "last_active_local": local_time(s.last_active),
        "limit_hit": s.limit_hit,
        "limit_text": s.limit_text,
        "near_limit": s.near_limit,
        "user_turns": len(s.user_msgs),
        "last_user_msg": _truncate(" ".join(last_user.split()), 160),
    }


def print_table(sessions: list[Session]) -> None:
    if not sessions:
        print("No sessions found for this repo.")
        return
    for s in sessions:
        mark = "LIMIT" if s.limit_hit else ("near " if s.near_limit else "     ")
        print(f"{mark} {s.tool:6} {local_time(s.last_active):28} {s.id}  {s.title[:60]}")
        if not s.same_repo:
            print(f"      other repo: {s.cwd}")
        print(f"      last user: {summary(s)['last_user_msg']}")
        if s.limit_hit and s.limit_text:
            print(f"      limit: {' '.join(s.limit_text.split())[:160]}")


# ---------------------------------------------------------------- digest


def resolve_session(ref: str, tool: str) -> Session:
    path = Path(ref).expanduser()
    if not path.exists():
        candidates: list[Path] = []
        codex_root = codex_home() / "sessions"
        if tool in ("codex", "any") and codex_root.exists():
            candidates += codex_root.rglob(f"rollout-*{ref}*.jsonl")
        if tool in ("claude", "any"):
            candidates += (claude_home() / "projects").glob(f"*/{ref}*.jsonl")
            candidates += (claude_home() / "projects").glob(f"*/*/subagents/*{ref}*.jsonl")
        if not candidates:
            sys.exit(f"Session {ref!r}: no matching files.")
        if len(candidates) > 1:
            return _pick_interactive(ref, [_parse_any(p) for p in candidates])
        path = candidates[0]
    return _parse_any(path)


def _parse_any(path: Path) -> Session:
    return parse_codex(path) if path.name.startswith("rollout-") else parse_claude(path)


def _pick_interactive(ref: str, sessions: list[Session]) -> Session:
    """Disambiguate a fragment shared by subagents (Codex UUIDv7 ids share a time prefix).

    Keeps interactive sessions, as ``find`` does; a resumed thread spanning several
    files counts once (its latest file).
    """
    if exact := [s for s in sessions if s.id == ref]:
        return max(exact, key=lambda s: s.last_active)
    latest: dict[str, Session] = {}
    for s in sessions:
        if s.interactive and (s.id not in latest or s.last_active > latest[s.id].last_active):
            latest[s.id] = s
    if len(latest) == 1:
        return next(iter(latest.values()))
    listing = "\n".join(
        f"  {'interactive' if s.interactive else 'subagent   '} {local_time(s.last_active):28} {s.id}  {s.path}"
        for s in sorted(latest.values(), key=lambda s: s.last_active, reverse=True)[:10]
    )
    sys.exit(
        f"Session {ref!r}: {len(latest)} interactive sessions among {len(sessions)} matching files; "
        f"pass a full id or path. Newest:\n{listing}"
    )


def referenced_docs(session: Session) -> list[str]:
    seen: dict[str, None] = {}
    for text in [c.input for c in session.tool_calls] + session.user_msgs:
        for match in DOC_PATH_RE.findall(text):
            seen.setdefault(match, None)
    return list(seen)


def _user_section(msgs: list[str], budget: int) -> str:
    rendered = [f"{i}. {m}" for i, m in enumerate(msgs, 1)]
    body = "\n\n".join(rendered)
    if len(body) <= budget or len(rendered) <= 20:
        return body
    elided = len(rendered) - 20
    return "\n\n".join(rendered[:10] + [f"… [{elided} user messages elided] …"] + rendered[-10:])


def _assistant_section(session: Session, budget: int) -> str:
    msgs = [m for m in session.messages if m.role == "assistant"]
    kept: list[str] = []
    used = 0
    for m in reversed(msgs):
        text = ("**[final]** " if m.final and session.tool == "codex" else "") + _truncate(
            m.text, 4000 if m.final else 1200
        )
        if used + len(text) > budget:
            break
        kept.append(text)
        used += len(text)
    dropped = len(msgs) - len(kept)
    head = [f"… [{dropped} older assistant messages omitted] …"] if dropped else []
    return "\n\n---\n\n".join(head + list(reversed(kept)))


def find_subagents(session: Session) -> list[Session]:
    """Subagents spawned by ``session`` (any depth), unfinished ones first, then newest."""
    if session.tool == "claude":
        root = Path(session.path).with_suffix("") / "subagents"
        children = [parse_claude(p) for p in root.glob("agent-*.jsonl")] if root.exists() else []
    else:
        children = _codex_descendants(session)
    return sorted(children, key=lambda s: (s.status != "done", s.last_active), reverse=True)


def _codex_descendants(session: Session) -> list[Session]:
    started = datetime.fromisoformat(session.started).timestamp() if session.started else 0.0
    files = [p for p in (codex_home() / "sessions").rglob("rollout-*.jsonl") if p.stat().st_mtime >= started]
    by_parent: dict[str, list[Path]] = {}
    for p in files:
        meta = next(iter_records(p), {}).get("payload") or {}
        if meta.get("thread_source") == "subagent" and (parent := meta.get("parent_thread_id")):
            by_parent.setdefault(parent, []).append(p)
    found: list[Session] = []
    queue = [session.id]
    while queue:
        for p in by_parent.pop(queue.pop(), []):
            child = parse_codex(p, titles={})
            found.append(child)
            queue.append(child.id)
    return found


def note_dirs(session: Session) -> dict[str, list[str]]:
    """Directories of ledgers / reports / logs / scratch files the session touched, most-used first."""
    counts: dict[str, dict[str, None]] = {}
    for call in session.tool_calls:
        for match in NOTE_PATH_RE.findall(call.input):
            directory, _, name = match.rpartition("/")
            if NOTE_PATH_RE.fullmatch(directory) or any(skip in match for skip in NOTE_SKIP):
                continue  # ``a.md/b.md`` is two paths glued by a slash, not a directory
            if any(marker in match for marker in NOTE_MARKERS):
                counts.setdefault(directory, {})[name] = None
    ranked = sorted(counts.items(), key=lambda kv: len(kv[1]), reverse=True)[:NOTE_DIRS_SHOWN]
    return {d: list(names) for d, names in ranked}


def claude_scratch_dir(session: Session) -> Path | None:
    """Claude Code's per-session temp dir (``scratchpad/``, background ``tasks/*.output``)."""
    if session.tool != "claude":
        return None
    project_slug = Path(session.path).parent.name
    path = Path(tempfile.gettempdir()) / f"claude-{os.getuid()}" / project_slug / session.id
    return path if path.exists() else None


def _subagents_section(session: Session) -> str:
    children = find_subagents(session)
    if not children:
        return "_none_"
    rows = []
    for c in children:
        cwd = "" if c.cwd == session.cwd else f" · cwd `{c.cwd}`"
        report = " ".join(c.last_report.split()) or "_no report_"
        rows.append(
            f"- **{c.status or '?'}** — {c.agent_name or c.title} · last active {local_time(c.last_active)}{cwd}\n"
            f"  id `{c.id}` · `{c.path}`\n"
            f"  last report: {_truncate(report, SUBAGENT_REPORT_CHARS)}"
        )
    unfinished = sum(c.status != "done" for c in children)
    head = f"{len(children)} subagents, {unfinished} not done. Inspect one with `digest <path>`.\n"
    return head + "\n".join(rows)


def _notes_section(session: Session) -> str:
    lines = [
        f"- `{d}/` — {', '.join(names[-6:])}{f' (+{len(names) - 6} more)' if len(names) > 6 else ''}"
        for d, names in note_dirs(session).items()
    ]
    if scratch := claude_scratch_dir(session):
        listing = ", ".join(sorted(str(p.relative_to(scratch)) for p in scratch.rglob("*") if p.is_file())[:20])
        lines.append(f"- session temp dir `{scratch}/` — {listing or 'empty'}")
    return "\n".join(lines) or "_none_"


def render_digest(session: Session, max_chars: int) -> str:
    header = [
        f"# Session digest — {session.tool} `{session.id}`",
        "",
        f"- Title: {session.title}",
        f"- cwd: `{session.cwd}`",
        f"- Started: {local_time(session.started)} · Last active: {local_time(session.last_active)}",
        f"- File: `{session.path}`",
    ]
    if session.parent_id:
        header.append(f"- Subagent of `{session.parent_id}` · {session.agent_name} · status: {session.status}")
    if session.limit_text:
        header.append(f"- **Limit hit:** {' '.join(session.limit_text.split())}")
    files = "\n".join(f"- `{p}` ({op})" for p, op in session.files.items()) or "_none recorded_"
    docs = "\n".join(f"- `{d}`" for d in referenced_docs(session)) or "_none_"
    tools = (
        "\n\n".join(
            f"**{c.name}**\n```\n{_truncate(c.input, TOOL_INPUT_CHARS)}\n```\n→\n```\n{_truncate(c.output, TOOL_OUTPUT_CHARS)}\n```"
            for c in session.tool_calls[-LAST_TOOL_CALLS:]
        )
        or "_none_"
    )
    subagents = _subagents_section(session)
    notes = _notes_section(session)
    fixed = len("\n".join(header)) + len(files) + len(docs) + len(tools) + len(subagents) + len(notes)
    user = _user_section(session.user_msgs, max(max_chars - fixed, max_chars // 2))
    assistant = _assistant_section(session, max(max_chars - fixed - len(user), 2000))
    return "\n".join(
        header
        + ["", "## User messages (verbatim)", "", user or "_none_"]
        + ["", "## Assistant messages", "", assistant or "_none_"]
        + ["", "## Files touched", "", files]
        + ["", "## Docs referenced", "", docs]
        + ["", "## Subagents", "", subagents]
        + ["", "## Notes, logs & scratch", "", notes]
        + ["", f"## Last {LAST_TOOL_CALLS} tool calls", "", tools, ""]
    )


# ---------------------------------------------------------------- detect


def detect_agent() -> str:
    """Claude exports CLAUDECODE=1; Codex sets no marker, so walk the parent chain."""
    if os.environ.get("CLAUDECODE") == "1":
        return "claude"
    pid = os.getppid()
    while pid > 1:
        out = subprocess.run(["ps", "-o", "ppid=,args=", "-p", str(pid)], capture_output=True, text=True, check=False)
        ppid, _, args = out.stdout.strip().partition(" ")
        if out.returncode != 0 or not ppid.isdigit():
            break
        argv0 = os.path.basename(args.split()[0]) if args.split() else ""
        if argv0 in ("codex", "claude"):
            return argv0
        pid = int(ppid)
    return "unknown"


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_find = sub.add_parser("find")
    p_find.add_argument("--tool", choices=("codex", "claude", "any"), default="any")
    p_find.add_argument("--cwd", default=os.getcwd())
    p_find.add_argument("--days", type=float, default=3)
    p_find.add_argument("--json", action="store_true")
    p_find.add_argument("--all", action="store_true", help="include subagent / guardian / SDK sessions")
    p_find.add_argument("--anywhere", action="store_true", help="also list sessions of other repos (flagged same_repo)")
    p_digest = sub.add_parser("digest")
    p_digest.add_argument("session", help="session id (or unique fragment) or JSONL path")
    p_digest.add_argument("--tool", choices=("codex", "claude", "any"), default="any")
    p_digest.add_argument("--max-chars", type=int, default=40000)
    sub.add_parser("detect")
    args = parser.parse_args(argv)

    if args.cmd == "find":
        sessions = find_sessions(args.tool, args.cwd, args.days, args.all, args.anywhere)
        if args.json:
            print(json.dumps([summary(s) for s in sessions], indent=2, ensure_ascii=False))
        else:
            print_table(sessions)
    elif args.cmd == "digest":
        print(render_digest(resolve_session(args.session, args.tool), args.max_chars))
    else:
        print(detect_agent())


if __name__ == "__main__":
    main()
