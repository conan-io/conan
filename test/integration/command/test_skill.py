import argparse
import os
import re
import shlex

import pytest

import conan
from conan.api.conan_api import ConanAPI
from conan.cli.cli import Cli
from conan.cli.command import ConanArgumentParser
from conan.internal.util.files import load
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import TestClient

_SKILL_FOLDER = os.path.join(os.path.dirname(conan.__file__), "skills", "conan")
# Commands that no command parser sees: the Conan 1 commands that the skill shows on purpose, to
# translate them, and "conan --version", which the Cli answers itself
_UNPARSED_COMMANDS = {"conan profile new default --detect", "conan create . user/channel",
                      "conan user <user> -r <remote> -p <password>",
                      "conan upload <ref> --all -r <remote>", "conan --version"}


def _skill_commands():
    commands = set()
    for root, _, files in os.walk(_SKILL_FOLDER):
        for f in files:
            text = load(os.path.join(root, f))
            commands.update(re.findall(r"^(conan .+)$", text, re.MULTILINE))  # code blocks
            commands.update(re.findall(r"`(conan [^`]+)`", text))  # inline code
    return sorted(commands - _UNPARSED_COMMANDS)


@pytest.mark.parametrize("command", _skill_commands())
def test_skill_commands_parse(command, monkeypatch):
    """ Every Conan command in the skill must be accepted by the current command line parser """
    # Agents copy the skill commands as they are, so a typo or a renamed argument becomes a failed
    # command in every session. Running them would need network and real projects, so the
    # parser, stopped before the command runs, is the practical check
    class Parsed(Exception):
        pass

    def parse_only(parser, args=None, namespace=None):
        argparse.ArgumentParser.parse_args(parser, args, namespace)  # exits on a wrong argument
        raise Parsed()

    monkeypatch.setattr(ConanArgumentParser, "parse_args", parse_only)
    with pytest.raises(Parsed):
        Cli(ConanAPI(temp_folder())).run(shlex.split(command)[1:])


def test_skill_links_references():
    """ SKILL.md must link every reference, and every link must point to an existing reference """
    links = re.findall(r"\]\((references/[^)]+)\)", load(os.path.join(_SKILL_FOLDER, "SKILL.md")))
    files = [f"references/{f}" for f in os.listdir(os.path.join(_SKILL_FOLDER, "references"))
             if f.endswith(".md")]
    assert sorted(links) == sorted(files)


def test_skill_show():
    c = TestClient()
    c.run("skill show")
    footer = ("\n## Reading the references\n\n"
              "You are reading this skill through `conan skill show`, so its `references/` files "
              "are not on disk. Print them with:\n\n"
              "- `references/cross-building.md`: `conan skill show cross-building`\n"
              "- `references/recipes.md`: `conan skill show recipes`\n")
    assert c.stdout == load(os.path.join(_SKILL_FOLDER, "SKILL.md")) + footer


@pytest.mark.parametrize("reference", ["recipes", "references/recipes.md"])
def test_skill_show_reference(reference):
    c = TestClient()
    c.run(f"skill show {reference}")
    assert c.stdout == load(os.path.join(_SKILL_FOLDER, "references", "recipes.md")) + "\n"


def test_skill_show_unknown_reference():
    c = TestClient()
    c.run("skill show foo", assert_error=True)
    assert "ERROR: Unknown skill reference 'foo'. Available: cross-building, recipes" in c.out


@pytest.mark.parametrize("command", ["-h", "install -h", "graph info -h"])
def test_agent_help(command, monkeypatch):
    monkeypatch.setenv("AI_AGENT", "my-agent")
    c = TestClient()
    c.run(command)
    hint = "Coding agents: if you have not loaded the Conan skill, run `conan skill show`."
    assert c.stdout.endswith(f"\n\n{hint}\n")


@pytest.mark.parametrize("command", ["-h", "install -h", "graph info -h"])
def test_no_agent_help(command, monkeypatch):
    monkeypatch.setenv("AI_AGENT", "0")
    c = TestClient()
    c.run(command)
    assert "conan skill show" not in c.stdout
