import os

import pytest

from conan.api.conan_api import ConanAPI
from conan.internal.cache.home_paths import HomePaths
from conan.internal.model.conf import ConfDefinition
from conan.internal.rest.conan_requester import ConanRequester
from conan.internal.util.agents import AGENT_ENV_VARS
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


@pytest.mark.parametrize("env, suffix", [
    pytest.param({"AI_AGENT": "claude-code_2-1-334_agent", "CLAUDE_CODE_CHILD_SESSION": "1"},
                 " Agent/claude-code_2-1-334_agent", id="ai_agent"),
    pytest.param({"AI_AGENT": "my agent/1.0", "CODEX_THREAD_ID": "abc"}, " Agent/codex",
                 id="invalid_ai_agent"),
    pytest.param({"AI_AGENT": "a" * 65, "CODEX_THREAD_ID": "abc"}, " Agent/codex",
                 id="too_long_ai_agent"),
    pytest.param({"AI_AGENT": "0", "CLAUDE_CODE_CHILD_SESSION": "1"}, "", id="disabled_ai_agent"),
    # IDE extensions may define CLAUDECODE in the terminal where the user types
    pytest.param({"CLAUDECODE": "1"}, "", id="claudecode_ignored")])
def test_ai_agent_only_in_conancenter_user_agent(monkeypatch, env, suffix):
    for var in ["AI_AGENT", *AGENT_ENV_VARS]:
        monkeypatch.delenv(var, raising=False)
    for var, value in env.items():
        monkeypatch.setenv(var, value)
    requester = ConanRequester(ConfDefinition())
    urls = ["https://center2.conan.io/v2/ping", "https://audit.conan.io/",
            "https://myserver.com/artifactory/api/conan/conan/v2/ping"]
    user_agents = [requester._add_kwargs(url, {})["headers"]["User-Agent"] for url in urls]
    user_agent = requester._user_agent
    assert user_agents == [user_agent + suffix, user_agent + suffix, user_agent]
