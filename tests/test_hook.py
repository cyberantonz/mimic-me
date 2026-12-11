from __future__ import annotations

import io
import json
import subprocess
import sys
from typing import TYPE_CHECKING, Any

import pytest

from mimic_me import db, hook
from mimic_me.__main__ import main

if TYPE_CHECKING:
    from mimic_me.config import Config

INTERACTIVE = {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "1"}


def payload(prompt: str) -> io.StringIO:
    return io.StringIO(json.dumps({"session_id": "s", "hook_event_name": "UserPromptSubmit", "prompt": prompt}))


def stored(config: Config) -> list[str]:
    conn = db.connect(config.db_path)
    try:
        return [r[0] for r in conn.execute("SELECT text FROM prompts ORDER BY id")]
    finally:
        conn.close()


@pytest.fixture
def spawned(monkeypatch: pytest.MonkeyPatch) -> list[Config]:
    calls: list[Config] = []
    monkeypatch.setattr(hook, "spawn_worker", calls.append)
    return calls


def test_stores_my_prompt(config: Config, spawned: list[Config]) -> None:
    assert hook.handle(payload("hi there"), INTERACTIVE, config)
    assert stored(config) == ["hi there"]
    assert spawned == []


def test_skips_non_interactive_and_commands(config: Config, spawned: list[Config]) -> None:
    assert not hook.handle(payload("hi"), {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, config)
    assert not hook.handle(payload("/clear"), INTERACTIVE, config)
    assert not hook.handle(payload("<pasted_content>x</pasted_content>"), INTERACTIVE, config)
    assert not config.db_path.exists() or stored(config) == []


def test_spawns_worker_when_batch_is_ready(config: Config, spawned: list[Config]) -> None:
    for text in ("a", "b"):
        hook.handle(payload(text), INTERACTIVE, config)
    assert spawned == []
    hook.handle(payload("c"), INTERACTIVE, config)  # batch size is 3
    assert spawned == [config]


def test_spawn_worker_is_detached(config: Config, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_popen(cmd: list[str], **kwargs: Any) -> None:
        seen["cmd"] = cmd
        seen.update(kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    hook.spawn_worker(config)
    assert seen["cmd"] == [sys.executable, "-m", "mimic_me", "process"]
    assert seen["start_new_session"] is True
    assert seen["stdin"] is subprocess.DEVNULL


def test_main_hook_never_fails_or_prints(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MIMIC_ME_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "cli")
    monkeypatch.delenv("MIMIC_ME_WORKER", raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert main(["hook"]) == 0
    assert capsys.readouterr() == ("", "")
    assert "hook failed" in (tmp_path / "mimic_me.log").read_text()
