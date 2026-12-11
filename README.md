# mimic-me

A Claude Code `UserPromptSubmit` hook that collects **my own** prompts and keeps a small file of facts about
**how I talk**, updated by Haiku in the background.

## How it works

1. **Collect.** On every prompt the hook keeps only text I typed myself:
   - interactive sessions only: `claude -p` / SDK runs (`CLAUDE_CODE_ENTRYPOINT=sdk-*`,
     `CLAUDE_CODE_SESSION_ATTENDED=0`) and mimic-me's own Haiku calls are ignored;
   - slash commands (`/clear`, `/model`, skills, ...) are skipped;
   - `<pasted_content>` blocks are cut out, a prompt that is only a paste is skipped.
2. **Store.** Prompts go to SQLite (`mimic_me.sqlite3`), table `prompts`:

   | column         | meaning                                                  |
   |----------------|----------------------------------------------------------|
   | `id`           | autoincrement key                                        |
   | `text`         | the prompt, cleaned as above                             |
   | `created_at`   | UTC ISO timestamp                                        |
   | `removed_at`   | soft delete, set by hand; removed prompts are never used |
   | `processed_at` | when the prompt was fed into the facts file              |

3. **Distil.** When `MIMIC_ME_BATCH_SIZE` (10) unprocessed prompts pile up, the hook starts a detached worker.
   The worker loops: take a batch, send it with the current `facts.md` to Haiku
   (`claude -p --model haiku`, all hooks disabled, no tools), check/update the facts, write the file atomically,
   mark the batch processed. A lock file makes sure only one worker runs. A failed call leaves the batch
   unprocessed, so it is retried next time.
4. **Limit.** `facts.md` is kept under `MIMIC_ME_MAX_FACTS_BYTES` (8 KiB): Haiku is told the limit, a reply that is
   still too big is sent back once to be condensed, and as a last resort it is cut on a line boundary.

The hook prints nothing and always exits 0, so it never changes or blocks a prompt. Errors go to `mimic_me.log`.

`mimic_me.sqlite3`, `facts.md`, `mimic_me.log` and `mimic_me.lock` live in the repository root by default and are
git-ignored.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and a logged-in `claude` CLI. Python 3.9+ (`.python-version` pins the
system 3.9).

```bash
uv sync
uv run pre-commit install
```

Hook entry in `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/mimic-me/.venv/bin/python -m mimic_me hook"
          }
        ]
      }
    ]
  }
}
```

## Commands

```bash
uv run mimic-me process           # process full batches now
uv run mimic-me process --flush   # ... and the last, smaller batch too
uv run mimic-me rebuild           # start facts.md over from all prompts that are not removed
```

Soft-delete a prompt, then rebuild so it no longer counts:

```bash
sqlite3 mimic_me.sqlite3 "UPDATE prompts SET removed_at = datetime('now') WHERE id = 42"
uv run mimic-me rebuild
```

## Settings

| variable                   | default          |
|----------------------------|------------------|
| `MIMIC_ME_DATA_DIR`        | repository root  |
| `MIMIC_ME_DB`              | `<data dir>/mimic_me.sqlite3` |
| `MIMIC_ME_FACTS`           | `<data dir>/facts.md` |
| `MIMIC_ME_BATCH_SIZE`      | `10`             |
| `MIMIC_ME_MAX_FACTS_BYTES` | `8192`           |
| `MIMIC_ME_MODEL`           | `haiku`          |
| `MIMIC_ME_TIMEOUT`         | `300` seconds    |

## Development

```bash
uv run ruff check . && uv run ruff format .
uv run mypy
uv run pytest --cov=src --cov-config=tests/coverage.ini
```
