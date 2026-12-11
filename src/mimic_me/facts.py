"""Ask Haiku to merge new prompts into the facts file about how I talk, within a size limit."""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import TYPE_CHECKING, Callable

from mimic_me.filters import WORKER_ENV

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mimic_me.config import Config
    from mimic_me.db import Prompt

# Takes the full prompt text, returns the model's reply.
Runner = Callable[[str], str]

UPDATE_TEMPLATE = """\
You maintain a Markdown file of facts about HOW one person (Anton) talks when writing prompts \
to an AI coding assistant. The goal is that someone could later write exactly like this person. \
Refer to them by name or as "they"; do not assume pronouns.

Track style, not subject matter: languages and when they switch between them, register and tone, \
typical length and structure, punctuation, capitalisation, typos and slang, recurring words and \
phrases, how they give instructions, ask questions, push back, praise, and stress things. \
Do NOT record what the projects are about, names, paths, secrets or any other content facts. \
Pasted material has already been cut out of the prompts, so do not read anything into the gaps it left.

Rules:
- Check every existing fact against the new prompts: confirm, refine, generalise or drop it.
- Add new facts only when the prompts show them. Prefer patterns over one-offs.
- Short quoted examples in the original language are welcome.
- Write the file in English, grouped under a few headings, terse bullet points.
- The whole file MUST stay under {limit} bytes (UTF-8). Merge and cut the weakest facts to fit.
- Reply with the complete new file content only: no preamble, no code fences.

<current_facts>
{facts}
</current_facts>

<new_prompts>
{prompts}
</new_prompts>
"""

CONDENSE_TEMPLATE = """\
The Markdown file below is {size} bytes; it must be under {limit} bytes (UTF-8). \
Rewrite it shorter: merge overlapping bullets, drop the weakest facts, keep the structure. \
Reply with the complete new file content only: no preamble, no code fences.

<facts>
{facts}
</facts>
"""

FENCE_RE = re.compile(r"\A```[a-zA-Z]*\n(.*)\n```\Z", re.DOTALL)


class FactsError(RuntimeError):
    pass


def claude_runner(config: Config) -> Runner:
    """Run Haiku through `claude -p` with every hook disabled, so it can't trigger this or other hooks."""

    def run(prompt: str) -> str:
        cmd = [
            "claude",
            "-p",
            "--model",
            config.model,
            "--tools",
            "",
            "--no-session-persistence",
            "--settings",
            json.dumps({"disableAllHooks": True}),
        ]
        env = {**os.environ, WORKER_ENV: "1"}
        result = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True, timeout=config.timeout_seconds, env=env, check=False
        )
        if result.returncode != 0:
            raise FactsError(
                f"claude exited with {result.returncode}: {result.stderr.strip() or result.stdout.strip()}"
            )
        return result.stdout

    return run


def format_prompts(prompts: Sequence[Prompt]) -> str:
    return "\n".join(f'<prompt id="{p.id}" at="{p.created_at}">\n{p.text}\n</prompt>' for p in prompts)


def clean_reply(reply: str) -> str:
    text = reply.strip()
    match = FENCE_RE.match(text)
    if match:
        text = match.group(1).strip()
    return text + "\n" if text else ""


def size(text: str) -> int:
    return len(text.encode("utf-8"))


def truncate(text: str, limit: int) -> str:
    """Last resort: cut whole lines so the file fits."""
    kept: list[str] = []
    total = 0
    for line in text.splitlines(keepends=True):
        total += size(line)
        if total > limit:
            break
        kept.append(line)
    return "".join(kept)


def update_facts(current: str, prompts: Sequence[Prompt], runner: Runner, limit: int) -> str:
    """Return the new facts text; raise FactsError when the model gives nothing usable."""
    reply = clean_reply(
        runner(UPDATE_TEMPLATE.format(limit=limit, facts=current.strip() or "(empty)", prompts=format_prompts(prompts)))
    )
    if not reply:
        raise FactsError("model returned an empty facts file")
    if size(reply) > limit:
        condensed = clean_reply(runner(CONDENSE_TEMPLATE.format(size=size(reply), limit=limit, facts=reply)))
        if condensed:
            reply = condensed
    if size(reply) > limit:
        reply = truncate(reply, limit)
    return reply


def read_facts(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def write_facts(path: Path, text: str) -> None:
    """Write atomically so a reader never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
