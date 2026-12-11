"""Decide which prompts are mine: typed in an interactive session, not a command, not a paste."""

from __future__ import annotations

import re
from collections.abc import Mapping

# Both <pasted_content> and <pasted_content id="..."> forms occur, closing tags may carry the id too.
PASTED_RE = re.compile(r"[ \t]*<pasted_content\b[^>]*>.*?</pasted_content\b[^>]*>[ \t]*", re.DOTALL)
WORKER_ENV = "MIMIC_ME_WORKER"


def is_interactive(env: Mapping[str, str]) -> bool:
    """True for a person typing in a session; False for claude -p / SDK runs and our own worker."""
    if env.get(WORKER_ENV):
        return False
    if env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return False
    return env.get("CLAUDE_CODE_SESSION_ATTENDED") != "0"


def clean_prompt(text: str) -> str | None:
    """Return the text I typed myself, or None when nothing of mine is left."""
    if text.lstrip().startswith("/"):
        return None
    # A paste and the spaces around it collapse to one space, so the gap doesn't look like my typing.
    stripped = PASTED_RE.sub(" ", text)
    stripped = re.sub(r"\n[ \t]+\n", "\n\n", stripped)
    stripped = re.sub(r"\n{3,}", "\n\n", stripped).strip()
    return stripped or None
