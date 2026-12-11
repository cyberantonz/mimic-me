"""Command line: `hook` for Claude Code, `process` and `rebuild` for the worker and manual runs."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence

from mimic_me import hook, worker
from mimic_me.config import load_config
from mimic_me.facts import claude_runner

log = logging.getLogger("mimic_me")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mimic-me")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hook", help="UserPromptSubmit hook: read the payload from stdin and store the prompt")
    proc = sub.add_parser("process", help="update the facts file from unprocessed prompts")
    proc.add_argument("--flush", action="store_true", help="also process a last batch smaller than the batch size")
    sub.add_parser("rebuild", help="rebuild the facts file from scratch from all prompts that are not removed")
    args = parser.parse_args(argv)

    config = load_config()
    config.log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(str(config.log_path), encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(process)d %(levelname)s %(name)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)

    if args.command == "hook":
        try:
            hook.handle(sys.stdin, os.environ, config)
        except Exception:
            # Never break the user's prompt because of this hook.
            log.exception("hook failed")
        return 0

    runner = claude_runner(config)
    try:
        if args.command == "process":
            count = worker.process(config, runner, flush=args.flush)
        else:
            count = worker.rebuild(config, runner)
    except Exception:
        log.exception("%s failed", args.command)
        raise
    log.info("%s: %d prompts processed", args.command, count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
