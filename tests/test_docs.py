"""The commands in the documentation exist, with the options shown."""

import re
import shlex
from pathlib import Path

import click
import pytest

from terraintel.cli import cli

ROOT = Path(__file__).parent.parent
FOUND = [(path.name, line) for path in (ROOT / "README.md", ROOT / "docs" / "COMMANDS.md", ROOT / "docs" / "HOSTING.md")
         for line in re.findall(r"(?:^|`)terraintel ([a-z][^`\n]*)", path.read_text("utf-8"), re.MULTILINE)]


@pytest.mark.parametrize("line", sorted({line for _, line in FOUND}))
def test_documented_command_is_real(line):
    command, words = cli, shlex.split(line)
    while words and isinstance(command, click.Group) and words[0] in command.commands:
        command = command.commands[words.pop(0)]
    assert command is not cli, "no such command"
    known = {name for parameter in command.params for name in parameter.opts}
    assert {word for word in words if word.startswith("-")} <= known
    assert not words or any(isinstance(p, (click.Argument, click.Option)) for p in command.params)


def test_every_command_is_documented():
    text = " ".join(line for name, line in FOUND if name == "COMMANDS.md")
    assert [name for name in cli.commands if name not in text.split()] == []
