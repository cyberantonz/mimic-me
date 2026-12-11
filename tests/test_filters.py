from __future__ import annotations

import pytest

from mimic_me.filters import clean_prompt, is_interactive


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "1"}, True),
        ({"CLAUDE_CODE_ENTRYPOINT": "cli"}, True),
        ({"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "CLAUDE_CODE_SESSION_ATTENDED": "0"}, False),
        ({"CLAUDE_CODE_ENTRYPOINT": "sdk-py"}, False),
        ({"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "0"}, False),
        ({"CLAUDE_CODE_ENTRYPOINT": "cli", "MIMIC_ME_WORKER": "1"}, False),
    ],
)
def test_is_interactive(env: dict[str, str], expected: bool) -> None:
    assert is_interactive(env) is expected


def test_plain_prompt_is_kept() -> None:
    assert clean_prompt("  OOOok, here we are\n") == "OOOok, here we are"


@pytest.mark.parametrize("text", ["/clear", "  /model haiku", "/dialectic-research ai"])
def test_slash_commands_are_skipped(text: str) -> None:
    assert clean_prompt(text) is None


def test_pasted_content_is_stripped() -> None:
    text = 'look at this\n<pasted_content id="7bf1">\nTraceback...\n</pasted_content id="7bf1">\n\n\n\nwhat is wrong?'
    assert clean_prompt(text) == "look at this\n\nwhat is wrong?"


def test_plain_pasted_tags_and_several_blocks() -> None:
    text = "a <pasted_content>x</pasted_content> b <pasted_content>\ny\n</pasted_content> c"
    assert clean_prompt(text) == "a b c"


@pytest.mark.parametrize("text", ["", "   ", '<pasted_content id="1">\nonly paste\n</pasted_content id="1">'])
def test_nothing_of_mine_left(text: str) -> None:
    assert clean_prompt(text) is None


def test_inline_paste_leaves_single_space() -> None:
    assert clean_prompt('look <pasted_content id="1">junk</pasted_content id="1"> fix it plz') == "look fix it plz"


def test_my_own_double_spaces_are_kept() -> None:
    assert clean_prompt("so  what") == "so  what"
