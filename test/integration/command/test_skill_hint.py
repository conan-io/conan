import textwrap

import pytest

from conan.internal.util.agents import SKILL_URL
from conan.test.utils.tools import TestClient

HINT = ("Coding agents: the Conan skill covers the Conan 2 workflow and common errors. "
        f"If you have not loaded it, read {SKILL_URL}\n")


@pytest.mark.parametrize("command, error", [
    ("install --requires=pkg/1.0", "ERROR: Package 'pkg/1.0' not resolved: No remote defined.\n"),
    ("install . --install-folder=build",
     "conan install: error: unrecognized arguments: --install-folder=build\n")])
def test_skill_hint_in_errors(command, error, monkeypatch):
    c = TestClient()
    monkeypatch.setenv("AI_AGENT", "my-agent")
    c.run(command, assert_error=True)
    assert f"{error}{HINT}" in c.stderr
    monkeypatch.setenv("AI_AGENT", "0")
    c.run(command, assert_error=True)
    assert error in c.stderr and "Coding agents" not in c.out


def test_skill_hint_unexpected_error(monkeypatch):
    c = TestClient()
    c.save_home({"extensions/commands/cmd_boom.py": textwrap.dedent("""
        from conan.cli.command import conan_command

        @conan_command()
        def boom(conan_api, parser, *args):
            '''Fails'''
            raise RuntimeError("boom")
        """)})
    monkeypatch.setenv("AI_AGENT", "my-agent")
    c.run("boom", assert_error=True)
    assert f"ERROR: boom\n{HINT}" in c.stderr


@pytest.mark.parametrize("command", ["profile list", "install -h"])
def test_no_skill_hint_without_error(command, monkeypatch):
    monkeypatch.setenv("AI_AGENT", "my-agent")
    c = TestClient()
    c.run(command)
    assert "Coding agents" not in c.out
