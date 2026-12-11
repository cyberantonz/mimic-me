"""Paths and limits, overridable through MIMIC_ME_* environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

# src/mimic_me/config.py -> repository root
REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_BATCH_SIZE = 10
DEFAULT_MAX_FACTS_BYTES = 8 * 1024
DEFAULT_MODEL = "haiku"
DEFAULT_TIMEOUT_SECONDS = 300


@dataclass(frozen=True)
class Config:
    db_path: Path
    facts_path: Path
    log_path: Path
    lock_path: Path
    batch_size: int
    max_facts_bytes: int
    model: str
    timeout_seconds: int


def load_config(env: Mapping[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    data_dir = Path(env.get("MIMIC_ME_DATA_DIR", str(REPO_ROOT)))
    return Config(
        db_path=Path(env.get("MIMIC_ME_DB", str(data_dir / "mimic_me.sqlite3"))),
        facts_path=Path(env.get("MIMIC_ME_FACTS", str(data_dir / "facts.md"))),
        log_path=data_dir / "mimic_me.log",
        lock_path=data_dir / "mimic_me.lock",
        batch_size=max(1, int(env.get("MIMIC_ME_BATCH_SIZE", DEFAULT_BATCH_SIZE))),
        max_facts_bytes=max(1024, int(env.get("MIMIC_ME_MAX_FACTS_BYTES", DEFAULT_MAX_FACTS_BYTES))),
        model=env.get("MIMIC_ME_MODEL", DEFAULT_MODEL),
        timeout_seconds=int(env.get("MIMIC_ME_TIMEOUT", DEFAULT_TIMEOUT_SECONDS)),
    )
