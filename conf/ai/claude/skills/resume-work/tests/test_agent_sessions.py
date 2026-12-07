import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agent_sessions as a

CWD = "/work/repo"


def write_jsonl(path: Path, records: list) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [r if isinstance(r, str) else json.dumps(r) for r in records]
    path.write_text("\n".join(lines) + "\n")
    return path


def codex_msg(role: str, text: str, phase: str | None = None) -> dict:
    kind = "input_text" if role == "user" else "output_text"
    payload = {"type": "message", "role": role, "content": [{"type": kind, "text": text}]}
    if phase:
        payload["phase"] = phase
    return {"timestamp": "2026-10-16T10:00:00Z", "type": "response_item", "payload": payload}


def codex_meta(sid: str = "codex-1", cwd: str = CWD) -> dict:
    return {"timestamp": "2026-10-16T09:00:00Z", "type": "session_meta", "payload": {"id": sid, "cwd": cwd}}


CODEX_LIMIT = {
    "timestamp": "2026-10-16T11:00:00Z",
    "type": "event_msg",
    "payload": {
        "type": "task_complete",
        "error": {
            "message": "You’ve hit your usage limit. Try again at 11:29 PM.",
            "codex_error_info": "usage_limit_exceeded",
        },
    },
}
CODEX_PATCH = {
    "type": "response_item",
    "payload": {
        "type": "custom_tool_call",
        "call_id": "c1",
        "name": "exec",
        "input": 'tools.apply_patch("*** Begin Patch\\n*** Update File: src/app.py\\n*** Add File: docs/plans/x-handoff.md\\n")',
    },
}


def claude_user(text, **extra) -> dict:
    return {
        "type": "user",
        "cwd": CWD,
        "sessionId": "claude-1",
        "timestamp": "2026-10-16T10:00:00Z",
        "message": {"role": "user", "content": text},
        **extra,
    }


def claude_assistant(blocks: list, **extra) -> dict:
    return {
        "type": "assistant",
        "cwd": CWD,
        "sessionId": "claude-1",
        "timestamp": "2026-10-16T10:01:00Z",
        "message": {"role": "assistant", "content": blocks},
        **extra,
    }


CLAUDE_LIMIT = claude_assistant(
    [{"type": "text", "text": "You've hit your session limit · resets 7pm (Europe/Moscow)"}],
    isApiErrorMessage=True,
    error="rate_limit",
)


class TestCodex(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"CODEX_HOME": str(self.tmp)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def rollout(self, records: list, name: str = "rollout-2026-10-16T09-00-00-codex-1.jsonl") -> Path:
        return write_jsonl(self.tmp / "sessions/2026/10/16" / name, records)

    def test_limit_hit_detected(self) -> None:
        s = a.parse_codex(
            self.rollout([codex_meta(), codex_msg("user", "do X"), codex_msg("assistant", "on it"), CODEX_LIMIT])
        )
        self.assertTrue(s.limit_hit)
        self.assertIn("11:29 PM", s.limit_text)
        self.assertEqual(s.user_msgs, ["do X"])

    def test_activity_after_limit_clears_hit(self) -> None:
        s = a.parse_codex(
            self.rollout([codex_meta(), codex_msg("user", "do X"), CODEX_LIMIT, codex_msg("user", "retry")])
        )
        self.assertFalse(s.limit_hit)

    def test_injected_user_content_dropped(self) -> None:
        injected = {
            "type": "response_item",
            "payload": {
                "type": "message",
                "role": "user",
                "content": [
                    {"type": "input_text", "text": "# AGENTS.md instructions for /work/repo\n..."},
                    {"type": "input_text", "text": "<environment_context>\n<cwd>/work/repo</cwd>"},
                ],
            },
        }
        s = a.parse_codex(self.rollout([codex_meta(), injected, codex_msg("user", "real ask")]))
        self.assertEqual(s.user_msgs, ["real ask"])

    def test_patch_files_and_docs(self) -> None:
        s = a.parse_codex(self.rollout([codex_meta(), codex_msg("user", "see docs/specs/a.md"), CODEX_PATCH]))
        self.assertEqual(s.files, {"src/app.py": "edit", "docs/plans/x-handoff.md": "add"})
        self.assertEqual(a.referenced_docs(s), ["docs/plans/x-handoff.md", "docs/specs/a.md"])

    def test_malformed_line_skipped_and_title_from_index(self) -> None:
        write_jsonl(
            self.tmp / "session_index.jsonl",
            [{"id": "codex-1", "thread_name": "Old"}, {"id": "codex-1", "thread_name": "New"}],
        )
        s = a.parse_codex(self.rollout([codex_meta(), '{"truncated', codex_msg("user", "hi")]))
        self.assertEqual(s.title, "New")
        self.assertEqual(s.user_msgs, ["hi"])

    def test_near_limit_from_token_count(self) -> None:
        tc = {
            "type": "event_msg",
            "payload": {"type": "token_count", "rate_limits": {"primary": {"used_percent": 97.0}}},
        }
        self.assertTrue(a.parse_codex(self.rollout([codex_meta(), tc])).near_limit)


class TestClaude(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def session(self, records: list) -> Path:
        return write_jsonl(self.tmp / "projects/-work-repo/claude-1.jsonl", records)

    def test_limit_hit_detected(self) -> None:
        s = a.parse_claude(
            self.session([claude_user("do Y"), claude_assistant([{"type": "text", "text": "ok"}]), CLAUDE_LIMIT])
        )
        self.assertTrue(s.limit_hit)
        self.assertIn("resets 7pm", s.limit_text)

    def test_auth_failure_is_not_limit(self) -> None:
        auth = claude_assistant(
            [{"type": "text", "text": "Login expired"}], isApiErrorMessage=True, error="authentication_failed"
        )
        s = a.parse_claude(self.session([claude_user("do Y"), auth]))
        self.assertFalse(s.limit_hit)
        self.assertIsNone(s.limit_text)

    def test_notifications_after_limit_keep_hit(self) -> None:
        records = [
            claude_user("do Y"),
            CLAUDE_LIMIT,
            claude_user("<task-notification>\n<task-id>x</task-id>"),
            claude_user("Another Claude session sent a message:\n<agent-message>"),
            {"type": "system", "subtype": "turn_duration"},
            {"type": "last-prompt", "lastPrompt": "do Y"},
        ]
        self.assertTrue(a.parse_claude(self.session(records)).limit_hit)

    def test_user_reply_after_limit_clears_hit(self) -> None:
        s = a.parse_claude(self.session([claude_user("do Y"), CLAUDE_LIMIT, claude_user("continue")]))
        self.assertFalse(s.limit_hit)

    def test_reminders_stripped_commands_kept_and_edits_recorded(self) -> None:
        records = [
            claude_user("fix it<system-reminder>noise</system-reminder>"),
            claude_user("<command-name>/handoff</command-name>\n<command-args>--clip</command-args>"),
            claude_user("<local-command-stdout>x</local-command-stdout>"),
            claude_user("meta", isMeta=True),
            claude_assistant(
                [{"type": "tool_use", "id": "t1", "name": "Edit", "input": {"file_path": "/work/repo/a.py"}}]
            ),
            claude_user([{"type": "tool_result", "tool_use_id": "t1", "content": "done"}]),
            {"type": "ai-title", "aiTitle": "Fix thing"},
        ]
        s = a.parse_claude(self.session(records))
        self.assertEqual(s.user_msgs, ["fix it", "/handoff --clip"])
        self.assertEqual(s.files, {"/work/repo/a.py": "edit"})
        self.assertEqual(s.tool_calls[0].output, "done")
        self.assertEqual(s.title, "Fix thing")


class TestFindAndDigest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        (self.repo / "sub").mkdir(parents=True)
        env = {"CODEX_HOME": str(self.tmp / "codex"), "CLAUDE_CONFIG_DIR": str(self.tmp / "claude")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cwd_matches_subdirs_and_worktrees_only(self) -> None:
        root = str(self.repo)
        self.assertTrue(a.cwd_matches(root, root))
        self.assertTrue(a.cwd_matches(f"{root}/.claude/worktrees/agent-1", root))
        self.assertFalse(a.cwd_matches(f"{root}-other", root))
        self.assertFalse(a.cwd_matches("", root))

    def test_find_sorts_limit_hit_first_and_filters_repo(self) -> None:
        sessions = self.tmp / "codex/sessions/2026/10/16"
        write_jsonl(
            sessions / "rollout-a-hit.jsonl",
            [codex_meta("hit", str(self.repo / "sub")), codex_msg("user", "x"), CODEX_LIMIT],
        )
        write_jsonl(
            sessions / "rollout-b-new.jsonl",
            [codex_meta("newer", str(self.repo)), {**codex_msg("user", "y"), "timestamp": "2026-10-16T23:00:00Z"}],
        )
        write_jsonl(sessions / "rollout-c-other.jsonl", [codex_meta("other", "/elsewhere"), codex_msg("user", "z")])
        found = a.find_sessions("codex", str(self.repo), days=1)
        self.assertEqual([s.id for s in found], ["hit", "newer"])

    def test_find_anywhere_ranks_this_repo_first_among_limit_hits(self) -> None:
        sessions = self.tmp / "codex/sessions/2026/10/16"
        other = {**CODEX_LIMIT, "timestamp": "2026-10-16T23:30:00Z"}
        write_jsonl(sessions / "rollout-a.jsonl", [codex_meta("other", "/elsewhere"), codex_msg("user", "x"), other])
        write_jsonl(sessions / "rollout-b.jsonl", [codex_meta("mine", str(self.repo)), codex_msg("user", "y"), CODEX_LIMIT])
        found = a.find_sessions("codex", str(self.repo), days=1, anywhere=True)
        self.assertEqual([(s.id, s.same_repo) for s in found], [("mine", True), ("other", False)])
        self.assertEqual([s.id for s in a.find_sessions("codex", str(self.repo), days=1)], ["mine"])

    def test_find_drops_guardian_and_dedupes_resumed_thread(self) -> None:
        sessions = self.tmp / "codex/sessions/2026/10/16"
        guardian = codex_meta("guard", str(self.repo))
        guardian["payload"] |= {"parent_thread_id": "main", "thread_source": "guardian_review"}
        write_jsonl(sessions / "rollout-g.jsonl", [guardian, codex_msg("user", "review"), CODEX_LIMIT])
        write_jsonl(sessions / "rollout-m1.jsonl", [codex_meta("main", str(self.repo)), codex_msg("user", "old")])
        write_jsonl(
            sessions / "rollout-m2.jsonl",
            [codex_meta("main", str(self.repo)), {**codex_msg("user", "new"), "timestamp": "2026-10-17T00:00:00Z"}],
        )
        found = a.find_sessions("codex", str(self.repo), days=1)
        self.assertEqual([(s.id, s.user_msgs) for s in found], [("main", ["new"])])
        self.assertEqual(len(a.find_sessions("codex", str(self.repo), days=1, include_all=True)), 2)

    def test_claude_sdk_session_not_interactive(self) -> None:
        path = write_jsonl(self.tmp / "claude/projects/-r/sdk.jsonl", [claude_user("review", entrypoint="sdk-py")])
        self.assertFalse(a.parse_claude(path).interactive)

    def test_digest_keeps_all_user_messages_under_budget(self) -> None:
        records = [codex_meta()]
        for i in range(8):
            records += [codex_msg("user", f"ask {i}"), codex_msg("assistant", "x" * 3000)]
        path = write_jsonl(self.tmp / "codex/sessions/rollout-d-codex-1.jsonl", records)
        out = a.render_digest(a.parse_codex(path), max_chars=6000)
        for i in range(8):
            self.assertIn(f"ask {i}", out)
        self.assertIn("older assistant messages omitted", out)

    def test_resolve_by_id_fragment(self) -> None:
        write_jsonl(self.tmp / "claude/projects/-r/abc123.jsonl", [claude_user("hello")])
        self.assertEqual(a.resolve_session("abc1", "any").tool, "claude")



def codex_subagent_meta(sid: str, parent: str, nickname: str, cwd: str = CWD) -> dict:
    meta = codex_meta(sid, cwd)
    meta["payload"] |= {
        "parent_thread_id": parent,
        "thread_source": "subagent",
        "agent_nickname": nickname,
        "agent_path": f"/root/{nickname.lower()}",
    }
    return meta


CODEX_STARTED = {"type": "event_msg", "payload": {"type": "task_started"}}
CODEX_DONE = {"type": "event_msg", "payload": {"type": "task_complete", "last_agent_message": "Wrote report.md"}}


class TestSubagents(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        env = {"CODEX_HOME": str(self.tmp / "codex"), "CLAUDE_CONFIG_DIR": str(self.tmp / "claude")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_codex_children_and_grandchildren_with_status(self) -> None:
        sessions = self.tmp / "codex/sessions/2026/10/16"
        parent = a.parse_codex(write_jsonl(sessions / "rollout-p.jsonl", [codex_meta("main"), codex_msg("user", "go")]))
        write_jsonl(sessions / "rollout-a.jsonl", [codex_subagent_meta("kid-done", "main", "Kant"), CODEX_STARTED, CODEX_DONE])
        write_jsonl(sessions / "rollout-b.jsonl", [codex_subagent_meta("kid-cut", "main", "Pascal"), CODEX_STARTED])
        write_jsonl(sessions / "rollout-c.jsonl", [codex_subagent_meta("grandkid", "kid-cut", "Euler"), CODEX_STARTED, CODEX_LIMIT])
        guardian = codex_meta("guard")
        guardian["payload"] |= {"parent_thread_id": "main", "thread_source": "guardian_review"}
        write_jsonl(sessions / "rollout-g.jsonl", [guardian])
        kids = {k.id: k for k in a.find_subagents(parent)}
        self.assertEqual(set(kids), {"kid-done", "kid-cut", "grandkid"})
        self.assertEqual(kids["kid-done"].status, "done")
        self.assertEqual(kids["kid-done"].last_report, "Wrote report.md")
        self.assertEqual(kids["kid-cut"].status, "running/cut off")
        self.assertEqual(kids["grandkid"].status, "limit")
        self.assertEqual(kids["kid-cut"].agent_name, "Pascal /root/pascal")
        self.assertEqual(a.find_subagents(parent)[-1].id, "kid-done")  # unfinished first

    def test_resolve_exact_subagent_id(self) -> None:
        sessions = self.tmp / "codex/sessions/2026/10/16"
        write_jsonl(sessions / "rollout-a-01ab.jsonl", [codex_subagent_meta("01ab", "main", "Kant")])
        write_jsonl(sessions / "rollout-b-01abcd.jsonl", [codex_meta("01abcd")])
        self.assertEqual(a.resolve_session("01ab", "codex").parent_id, "main")

    def test_claude_subagents_from_sidechain_dir(self) -> None:
        project = self.tmp / "claude/projects/-r"
        parent = a.parse_claude(write_jsonl(project / "claude-1.jsonl", [claude_user("go")]))
        sub = project / "claude-1/subagents"
        write_jsonl(sub / "agent-a1.jsonl", [claude_user("task", isSidechain=True), claude_assistant([{"type": "text", "text": "halfway"}])])
        (sub / "agent-a1.meta.json").write_text(json.dumps({"agentType": "general-purpose", "description": "Task 6", "finished": False}))
        write_jsonl(sub / "agent-a2.jsonl", [claude_user("task", isSidechain=True), claude_assistant([{"type": "text", "text": "all done"}])])
        (sub / "agent-a2.meta.json").write_text(json.dumps({"description": "Review", "finished": True}))
        kids = a.find_subagents(parent)
        self.assertEqual([(k.id, k.status, k.parent_id) for k in kids], [("agent-a1", "running/cut off", "claude-1"), ("agent-a2", "done", "claude-1")])
        self.assertEqual(kids[0].last_report, "halfway")
        self.assertEqual(a.resolve_session("agent-a1", "claude").agent_name, "general-purpose Task 6")
        self.assertIn("1 not done", a.render_digest(parent, 40000))

    def test_note_dirs_group_ledgers_and_skip_templates(self) -> None:
        s = a.Session(tool="codex", id="x", path="", cwd=CWD)
        cmds = [
            "cat .superpowers/sdd/plan/progress.md > .superpowers/sdd/plan/task-2-report.md",
            "pytest > .superpowers/sdd/plan/task-2-tests.log",
            "cat ~/.claude/plugins/cache/sp/skills/sdd/task-reviewer-prompt.md",
            "cat src/app.py docs/notes.txt",
        ]
        s.tool_calls = [a.ToolCall(str(i), "exec", c) for i, c in enumerate(cmds)]
        self.assertEqual(
            a.note_dirs(s),
            {".superpowers/sdd/plan": ["progress.md", "task-2-report.md", "task-2-tests.log"], "docs": ["notes.txt"]},
        )


if __name__ == "__main__":
    unittest.main()
