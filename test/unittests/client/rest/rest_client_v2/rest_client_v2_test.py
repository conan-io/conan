import pytest

from conan.internal.model.conf import ConfDefinition
from conan.internal.rest.conan_requester import ConanRequester
from conan.internal.rest.rest_client_v2 import RestV2Methods
from conan.internal.util.agents import AGENT_ENV_VARS
from unittest.mock import MagicMock, patch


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
def test_ai_agent_in_conancenter_user_agent(monkeypatch, env, suffix):
    for var in ["AI_AGENT", *AGENT_ENV_VARS]:
        monkeypatch.delenv(var, raising=False)
    for var, value in env.items():
        monkeypatch.setenv(var, value)
    requester = ConanRequester(ConfDefinition())
    rest_v2_methods = RestV2Methods("https://center2.conan.io", None, requester, None, True)
    remote_user_agent = rest_v2_methods.custom_headers.get("User-Agent", requester.user_agent)
    assert remote_user_agent == requester.user_agent + suffix
    assert "Agent/" not in requester.user_agent


@patch("conan.internal.rest.conan_requester.ConanRequester")
def test_check_credentials_set_token_to_unset_with_force_auth_true_and_token_none(requester_mock):
    return_status = MagicMock()
    return_status.status_code = 200
    requester_mock.get = MagicMock(return_value=return_status)

    rest_v2_methods = RestV2Methods("foo", None, requester_mock, None, True)
    rest_v2_methods.check_credentials(True)

    assert requester_mock.get.call_args[1]["auth"].bearer == "Bearer unset"


@patch("conan.internal.rest.conan_requester.ConanRequester")
def test_check_credentials_keep_token_none_with_force_auth_false_and_token_none(requester_mock):
    return_status = MagicMock()
    return_status.status_code = 200
    requester_mock.get = MagicMock(return_value=return_status)

    rest_v2_methods = RestV2Methods("foo", None, requester_mock, None, True)
    rest_v2_methods.check_credentials(False)

    assert requester_mock.get.call_args[1]["auth"].bearer is None
