"""Background loop: feed unprocessed prompts to Haiku batch by batch and update the facts file."""

from __future__ import annotations

import fcntl
import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING

from mimic_me import db
from mimic_me.facts import read_facts, update_facts, write_facts

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Iterator

    from mimic_me.config import Config
    from mimic_me.facts import Runner

log = logging.getLogger(__name__)


@contextmanager
def exclusive(config: Config) -> Iterator[bool]:
    """Yield True when this process got the worker lock, False when another worker holds it."""
    config.lock_path.parent.mkdir(parents=True, exist_ok=True)
    with config.lock_path.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.info("another worker is running")
            yield False
            return
        yield True


def _drain(conn: sqlite3.Connection, config: Config, runner: Runner, flush: bool) -> int:
    done = 0
    while True:
        waiting = db.count_pending(conn)
        if waiting == 0 or (waiting < config.batch_size and not flush):
            return done
        batch = db.pending(conn, config.batch_size)
        facts = update_facts(read_facts(config.facts_path), batch, runner, config.max_facts_bytes)
        write_facts(config.facts_path, facts)
        db.mark_processed(conn, [p.id for p in batch])
        done += len(batch)
        log.info("processed prompts %d..%d, facts %d bytes", batch[0].id, batch[-1].id, len(facts.encode()))


def process(config: Config, runner: Runner, flush: bool = False) -> int:
    """Process full batches (and the remainder too when flush is set). Return how many prompts were processed.

    Only one worker runs at a time; a second one exits at once and the running one picks up its prompts.
    """
    with exclusive(config) as acquired:
        if not acquired:
            return 0
        conn = db.connect(config.db_path)
        try:
            return _drain(conn, config, runner, flush)
        finally:
            conn.close()


def rebuild(config: Config, runner: Runner) -> int:
    """Start the facts file over from every prompt that is not removed."""
    with exclusive(config) as acquired:
        if not acquired:
            raise RuntimeError("a worker is running, try again later")
        conn = db.connect(config.db_path)
        try:
            db.reset_processed(conn)
            write_facts(config.facts_path, "")
            return _drain(conn, config, runner, flush=True)
        finally:
            conn.close()
