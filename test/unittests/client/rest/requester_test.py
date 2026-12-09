import os

import pytest

from conan.api.conan_api import ConanAPI
from conan.internal.cache.home_paths import HomePaths
from conan.internal.model.conf import ConfDefinition
from conan.internal.rest.conan_requester import ConanRequester
from conan.internal.util.agents import AGENT_ENV_VARS, ai_agent
from conan.internal.util.files import save
from conan.test.utils.test_files import temp_folder


def test_requester_reinit():
    """ Ensure the reinitialization of the requester gets the new global configuration """
    tmp_folder = temp_folder()
    home_path = HomePaths(tmp_folder)
    save(os.path.join(home_path.profiles_path, "default"), "")
    conan_api = ConanAPI(tmp_folder)
    save(os.path.join(home_path.global_conf_path), "core.net.http:timeout=(10, 20)")
    conan_api.reinit()
    assert conan_api._api_helpers.requester._timeout == (10, 20)


@pytest.mark.parametrize("env, agent", [
    ({"AI_AGENT": "claude-code_2-1-334_agent", "CLAUDE_CODE_CHILD_SESSION": "1"},
     "claude-code_2-1-334_agent"),
    ({"AI_AGENT": "claude-code_2-1-336_agent", "CLAUDE_CODE_REMOTE": "true"},
     "claude-code_2-1-336_agent-remote"),
    ({"AI_AGENT": "my agent/1.0", "CODEX_THREAD_ID": "abc"}, "codex"),
    ({"AI_AGENT": "a" * 65, "CODEX_THREAD_ID": "abc"}, "codex"),
    ({"AI_AGENT": "0", "CLAUDE_CODE_CHILD_SESSION": "1"}, None),
    ({"CLAUDECODE": "1"}, None)])  # IDE extensions may define it in the user's terminal
def test_ai_agent(monkeypatch, env, agent):
    for var in ["AI_AGENT", "CLAUDE_CODE_REMOTE", *AGENT_ENV_VARS]:
        monkeypatch.delenv(var, raising=False)
    for var, value in env.items():
        monkeypatch.setenv(var, value)
    assert ai_agent() == agent


def test_ai_agent_only_in_conancenter_user_agent(monkeypatch):
    monkeypatch.setenv("AI_AGENT", "my-agent")
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
    requester = ConanRequester(ConfDefinition())
    urls = ["https://center2.conan.io/v2/ping", "https://audit.conan.io/",
            "https://myserver.com/artifactory/api/conan/conan/v2/ping"]
    user_agents = [requester._add_kwargs(url, {})["headers"]["User-Agent"] for url in urls]
    user_agent = requester._user_agent
    assert user_agents == [f"{user_agent} Agent/my-agent", f"{user_agent} Agent/my-agent",
                           user_agent]
