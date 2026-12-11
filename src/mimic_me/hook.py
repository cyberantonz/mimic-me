"""UserPromptSubmit handler: store my prompt and wake the worker when a batch is ready.

It prints nothing (stdout of this hook would be added to Claude's context) and never fails the prompt.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from collections.abc import Mapping
from typing import IO, TYPE_CHECKING

from mimic_me import db
from mimic_me.filters import clean_prompt, is_interactive

if TYPE_CHECKING:
    from mimic_me.config import Config

log = logging.getLogger(__name__)


def spawn_worker(config: Config) -> None:
    """Start `mimic_me process` detached, so the prompt is not held up by the Haiku call."""
    with config.log_path.open("a") as out:
        subprocess.Popen(
            [sys.executable, "-m", "mimic_me", "process"],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
            close_fds=True,
        )


def handle(stdin: IO[str], env: Mapping[str, str], config: Config) -> bool:
    """Return True when the prompt was stored."""
    if not is_interactive(env):
        return False
    payload = json.load(stdin)
    text = clean_prompt(str(payload.get("prompt") or ""))
    if text is None:
        return False
    conn = db.connect(config.db_path)
    try:
        db.add_prompt(conn, text)
        ready = db.count_pending(conn) >= config.batch_size
    finally:
        conn.close()
    if ready:
        spawn_worker(config)
    return True
