import pytest

from conan.internal.util.agents import SKILL_URL
from conan.test.utils.tools import TestClient

HINT = f"Coding agents: if you have not loaded the Conan skill, read {SKILL_URL}\n"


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


@pytest.mark.parametrize("command", ["profile list", "install -h"])
def test_no_skill_hint_without_error(command, monkeypatch):
    monkeypatch.setenv("AI_AGENT", "my-agent")
    c = TestClient()
    c.run(command)
    assert "Coding agents" not in c.out
