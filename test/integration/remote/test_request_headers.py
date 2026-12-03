from conan.internal.model.conf import ConfDefinition
from conan.internal.rest.conan_requester import ConanRequester
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient, TestRequester


class RequesterClass(TestRequester):

    def get(self, url, headers=None, **kwargs):
        print(f"URL: {url}-HEADERS: {headers}")
        return super(RequesterClass, self).get(url, headers=headers, **kwargs)


def test_request_info_headers():
    c = TestClient(requester_class=RequesterClass, default_server_user=True)
    conanfile = GenConanfile("pkg", "0.1").with_settings('os', 'arch', 'compiler') \
                                          .with_shared_option(False)
    c.save({'conanfile.py': conanfile})
    c.run("export .")
    c.run("install --requires=pkg/0.1 -s arch=x86_64", assert_error=True)
    assert "'Conan-PkgID-Options': 'shared=False'" in c.out
    assert "'Conan-PkgID-Settings': 'arch=x86_64;" in c.out


def test_ai_agent_in_package_downloads(monkeypatch):
    monkeypatch.setenv("AI_AGENT", "my-agent")
    user_agents = set()

    class FileDownloadsRequester(TestRequester):
        def get(self, url, headers=None, **kwargs):
            if "/files/" in url:
                user_agents.add(headers["User-Agent"])
            return super().get(url, headers=headers, **kwargs)

    c = TestClient(requester_class=FileDownloadsRequester, default_server_user=True)
    c.save({"conanfile.py": GenConanfile("pkg", "0.1")})
    c.run("create .")
    c.run("upload * -r=default -c")
    c.run("remove * -c")
    c.run("install --requires=pkg/0.1")
    assert user_agents == {f"{ConanRequester(ConfDefinition()).user_agent} Agent/my-agent"}

