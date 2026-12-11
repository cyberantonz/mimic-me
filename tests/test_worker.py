from __future__ import annotations

import fcntl
from typing import TYPE_CHECKING

import pytest

from mimic_me import db, worker
from mimic_me.facts import FactsError, read_facts

if TYPE_CHECKING:
    from mimic_me.config import Config


class CountingRunner:
    """Returns a facts file that lists how many batches it has seen."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, prompt: str) -> str:
        self.calls.append(prompt)
        return f"# Facts\n- batches seen: {len(self.calls)}\n"


def add(config: Config, *texts: str) -> list[int]:
    conn = db.connect(config.db_path)
    try:
        return [db.add_prompt(conn, t) for t in texts]
    finally:
        conn.close()


def pending_count(config: Config) -> int:
    conn = db.connect(config.db_path)
    try:
        return db.count_pending(conn)
    finally:
        conn.close()


def test_processes_full_batches_only(config: Config) -> None:
    add(config, *[f"p{i}" for i in range(7)])  # batch size is 3
    runner = CountingRunner()
    assert worker.process(config, runner) == 6
    assert len(runner.calls) == 2
    assert pending_count(config) == 1
    assert read_facts(config.facts_path) == "# Facts\n- batches seen: 2\n"
    # The second call sees the facts written by the first one.
    assert "batches seen: 1" in runner.calls[1]


def test_processed_prompts_are_not_sent_again(config: Config) -> None:
    add(config, "a", "b", "c")
    runner = CountingRunner()
    worker.process(config, runner)
    add(config, "d", "e", "f")
    worker.process(config, runner)
    assert '">\na\n' in runner.calls[0]
    assert '">\na\n' not in runner.calls[1]
    assert '">\nd\n' in runner.calls[1]


def test_flush_processes_the_remainder(config: Config) -> None:
    add(config, "a")
    assert worker.process(config, CountingRunner()) == 0
    assert worker.process(config, CountingRunner(), flush=True) == 1
    assert pending_count(config) == 0


def test_failure_leaves_prompts_pending(config: Config) -> None:
    add(config, "a", "b", "c")
    config.facts_path.write_text("# old\n", encoding="utf-8")

    def broken(prompt: str) -> str:
        raise FactsError("boom")

    with pytest.raises(FactsError):
        worker.process(config, broken)
    assert pending_count(config) == 3
    assert read_facts(config.facts_path) == "# old\n"


def test_second_worker_exits_when_locked(config: Config) -> None:
    add(config, "a", "b", "c")
    with config.lock_path.open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert worker.process(config, CountingRunner()) == 0
        with pytest.raises(RuntimeError):
            worker.rebuild(config, CountingRunner())
    assert pending_count(config) == 3


def test_rebuild_skips_removed_prompts(config: Config) -> None:
    ids = add(config, "keep1", "gone", "keep2", "keep3")
    worker.process(config, CountingRunner(), flush=True)
    conn = db.connect(config.db_path)
    with conn:
        conn.execute("UPDATE prompts SET removed_at = ? WHERE id = ?", (db.now(), ids[1]))
    conn.close()

    runner = CountingRunner()
    assert worker.rebuild(config, runner) == 3
    sent = "".join(runner.calls)
    assert "gone" not in sent
    assert "keep1" in sent and "keep3" in sent
    # Rebuild starts from an empty facts file.
    assert "(empty)" in runner.calls[0]
