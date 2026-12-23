import os
import re

# CLAUDECODE is not used because IDE extensions may also define it in the terminal where the
# user types.
AGENT_ENV_VARS = {"CLAUDE_CODE_CHILD_SESSION": "claude-code", "CODEX_SANDBOX": "codex",
                  "CODEX_THREAD_ID": "codex", "CODEX_CI": "codex", "GEMINI_CLI": "gemini-cli",
                  "COPILOT_CLI": "copilot-cli", "CURSOR_AGENT": "cursor",
                  "OPENCODE": "opencode"}
SKILL_URL = "https://raw.githubusercontent.com/conan-io/skills/main/skills/conan/SKILL.md"
# Same variables and names as the ci-info package used by npm:
# https://github.com/watson/ci-info/blob/master/vendors.json
CI_ENV_VARS = {"GITHUB_ACTIONS": "github-actions", "GITLAB_CI": "gitlab-ci",
               "TF_BUILD": "azure-pipelines", "TEAMCITY_VERSION": "teamcity",
               "BITBUCKET_COMMIT": "bitbucket-pipelines", "CIRCLECI": "circleci",
               "BUILDKITE": "buildkite", "CODEBUILD_BUILD_ARN": "aws-codebuild",
               "bamboo_planKey": "bamboo", "APPVEYOR": "appveyor"}


def ai_agent():
    name = os.getenv("AI_AGENT", "")  # Proposed standard, its value is the agent name
    if name.lower() in ("0", "false", "no", "off"):
        return None
    # Claude Code on the web defines the same AI_AGENT as a local session
    suffix = "-remote" if os.getenv("CLAUDE_CODE_REMOTE") == "true" else ""
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):  # It can be sent in an HTTP header
        return name + suffix
    for var, agent in AGENT_ENV_VARS.items():
        if os.getenv(var):
            return agent + suffix
    return None


def ci_provider():
    ci = os.getenv("CI", "")
    if ci.lower() in ("0", "false", "no", "off"):
        return None
    # The Jenkins CLI also uses JENKINS_URL
    if os.getenv("JENKINS_URL") and os.getenv("BUILD_ID"):
        return "jenkins"
    for var, provider in CI_ENV_VARS.items():
        if os.getenv(var):
            return provider
    return "other" if ci else None


def skill_hint(error):
    """ Adds the link to the Conan skill to an error message when a coding agent runs Conan """
    if ai_agent():
        return (f"{error}\nCoding agents: the Conan skill covers the Conan 2 workflow and common "
                f"errors. If you have not loaded it, read {SKILL_URL}")
    return error
