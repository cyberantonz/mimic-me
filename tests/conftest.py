from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from mimic_me.config import load_config

if TYPE_CHECKING:
    from pathlib import Path

    from mimic_me.config import Config


@pytest.fixture
def config(tmp_path: Path) -> Config:
    return load_config({"MIMIC_ME_DATA_DIR": str(tmp_path), "MIMIC_ME_BATCH_SIZE": "3"})
