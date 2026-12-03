from urllib.parse import urlparse

from conan.internal.model.conf import ConfDefinition
from conan.internal.rest.conan_requester import ConanRequester
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient, TestRequester, TestServer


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


def test_ai_agent_only_in_conancenter_downloads(monkeypatch):
    monkeypatch.setenv("AI_AGENT", "my-agent")
    user_agents = set()

    class FileDownloadsRequester(TestRequester):
        def get(self, url, headers=None, **kwargs):
            if "/files/" in url:
                user_agents.add((urlparse(url).hostname, headers["User-Agent"]))
            return super().get(url, headers=headers, **kwargs)

        def _prepare_call(self, url, kwargs):  # Serve ConanCenter from its TestServer
            url = url.replace("https://center2.conan.io", servers["conancenter"].fake_url)
            return super()._prepare_call(url, kwargs)

    servers = {"conancenter": TestServer(), "private": TestServer()}
    c = TestClient(servers=servers, requester_class=FileDownloadsRequester,
                   inputs=["admin", "password"] * 2)
    c.run("remote update conancenter --url=https://center2.conan.io")
    c.save({"conanfile.py": GenConanfile("pkg", "0.1")})
    c.run("create .")
    c.run("upload * -r=conancenter -c")
    c.run("upload * -r=private -c")
    for remote in ("conancenter", "private"):
        c.run("remove * -c")
        c.run(f"install --requires=pkg/0.1 -r={remote}")
    user_agent = ConanRequester(ConfDefinition())._user_agent
    assert user_agents == {("center2.conan.io", f"{user_agent} Agent/my-agent"),
                           (urlparse(servers["private"].fake_url).hostname, user_agent)}
