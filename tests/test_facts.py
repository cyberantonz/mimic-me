from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING, Any

import pytest

from mimic_me import facts
from mimic_me.db import Prompt
from mimic_me.facts import FactsError, clean_reply, read_facts, truncate, update_facts, write_facts

if TYPE_CHECKING:
    from mimic_me.config import Config

PROMPTS = [Prompt(id=1, text="OOOok, here we are", created_at="2026-12-11T10:00:00+00:00")]


class FakeRunner:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self.replies.pop(0)


def test_update_sends_facts_and_prompts() -> None:
    runner = FakeRunner("# Style\n- writes 'OOOok'\n")
    result = update_facts("# Style\n- terse\n", PROMPTS, runner, limit=1000)
    assert result == "# Style\n- writes 'OOOok'\n"
    assert len(runner.calls) == 1
    assert "- terse" in runner.calls[0]
    assert '<prompt id="1"' in runner.calls[0]
    assert "OOOok, here we are" in runner.calls[0]
    assert "under 1000 bytes" in runner.calls[0]


def test_empty_facts_marked_empty() -> None:
    runner = FakeRunner("x")
    update_facts("", PROMPTS, runner, limit=1000)
    assert "<current_facts>\n(empty)\n</current_facts>" in runner.calls[0]


def test_empty_reply_is_an_error() -> None:
    with pytest.raises(FactsError):
        update_facts("", PROMPTS, FakeRunner("  \n"), limit=1000)


def test_too_big_reply_is_condensed() -> None:
    runner = FakeRunner("x" * 2000, "short\n")
    assert update_facts("", PROMPTS, runner, limit=1024) == "short\n"
    assert "2001 bytes" in runner.calls[1]


def test_still_too_big_is_truncated_on_lines() -> None:
    big = "".join(f"- fact {i}\n" for i in range(300))
    result = update_facts("", PROMPTS, FakeRunner(big, big), limit=1024)
    assert len(result.encode()) <= 1024
    assert result.endswith("\n")
    assert big.startswith(result)


def test_truncate_counts_utf8_bytes() -> None:
    text = "привет\n" * 10  # 13 bytes per line
    assert truncate(text, 30) == "привет\nпривет\n"


def test_clean_reply_strips_fences() -> None:
    assert clean_reply("```markdown\n# Facts\n- a\n```") == "# Facts\n- a\n"
    assert clean_reply("  # Facts\n") == "# Facts\n"
    assert clean_reply("") == ""


def test_read_write_facts(config: Config) -> None:
    assert read_facts(config.facts_path) == ""
    write_facts(config.facts_path, "# Facts\n")
    assert read_facts(config.facts_path) == "# Facts\n"
    assert not config.facts_path.with_name("facts.md.tmp").exists()


def test_claude_runner_disables_hooks(config: Config, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen["cmd"] = cmd
        seen.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout="# Facts\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert facts.claude_runner(config)("hello") == "# Facts\n"
    cmd = seen["cmd"]
    assert cmd[:4] == ["claude", "-p", "--model", "haiku"]
    assert json.loads(cmd[cmd.index("--settings") + 1]) == {"disableAllHooks": True}
    assert cmd[cmd.index("--tools") + 1] == ""
    assert seen["input"] == "hello"
    assert seen["env"]["MIMIC_ME_WORKER"] == "1"


def test_claude_runner_failure(config: Config, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not logged in")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(FactsError, match="not logged in"):
        facts.claude_runner(config)("hello")
