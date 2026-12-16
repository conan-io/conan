import re

import pytest

from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient, TestRequester


def test_offline():
    c = TestClient(servers={"default": None}, requester_class=None)
    c.save({"conanfile.py": GenConanfile("pkg", "0.1")})
    c.run("create .")
    c.run("install --requires=pkg/0.1")
    # doesn't fail, install without issues
    assert "Install finished successfully" in c.out


def test_offline_uploaded():
    c = TestClient(default_server_user=True)
    c.save({"conanfile.py": GenConanfile("pkg")})
    c.run("create . --version=0.1")
    c.run("create . --version=0.2")
    c.run("upload * -r=default -c")
    c.run("remove * -c")
    c.run("install --requires=pkg/0.1")
    assert "Install finished successfully" in c.out
    c.servers = {"default": None}
    c.run("install --requires=pkg/0.1")
    assert "Install finished successfully" in c.out
    # Lets make sure the server is broken
    c.run("install --requires=pkg/0.2", assert_error=True)
    assert "ERROR: Package 'pkg/0.2' not resolved" in c.out


def test_offline_build_requires():
    """
    When there are tool-requires that are not installed locally, Conan will try to check
    its existence in the remote, because that package might be needed later. Even if some
    packages can be marked later as "skip" and not fail, that cannot be known a priori, so if the
    package is not in the cache, it will be checked in servers
    https://github.com/conan-io/conan/issues/15339

    Approaches to avoid the WARNING:
    - conan remote disable <remotes>
    - conan install ... -nr (--no-remotes)
    - prepopulate the cache with all tool-requires with `-c:a tools.graph:skip_binaries=False`
    """
    c = TestClient(default_server_user=True)
    c.save({"tool/conanfile.py": GenConanfile("tool", "0.1"),
            "lib/conanfile.py": GenConanfile("pkg", "0.1").with_tool_requires("tool/0.1")})
    c.run("create tool")
    c.run("create lib")
    c.run("upload * -r=default -c")
    c.run("remove * -c")
    c.run("install --requires=pkg/0.1")
    assert "Install finished successfully" in c.out

    class MyHttpRequester(TestRequester):

        def get(self, _, **kwargs):
            from requests.exceptions import ConnectionError
            raise ConnectionError("ALL BAD")

    c.requester_class = MyHttpRequester
    # this will fail
    c.run("install --requires=pkg/0.1", assert_error=True)
    assert "ERROR: Failed checking for binary 'tool/0.1:da39a3ee5e6b4b0d3255bfef95601890afd80709'" \
           in c.out
    # Explicitly telling that no-remotes, works
    c.run("install --requires=pkg/0.1 -nr")
    assert "tool/0.1: WARN" not in c.out
    assert "Install finished successfully" in c.out

    # graph info also breaks
    c.run("graph info --requires=pkg/0.1", assert_error=True)
    assert "ERROR: Failed checking for binary 'tool/0.1:da39a3ee5e6b4b0d3255bfef95601890afd80709'" \
           in c.out

    c.run("graph info --requires=pkg/0.1 -nr")
    assert "tool/0.1: WARN" not in c.out
    assert re.search(r"Skipped build binaries(\s*)tool/0.1", c.out)


@pytest.mark.parametrize("path", ["--requires=pkg/0.1", "txt", "py"])
def test_root_requirement_not_resolved(path):
    """ A root without name does not say who requires the package, and an error that already
    ends in a period does not get another one
    """
    class MyHttpRequester(TestRequester):
        def get(self, _, **kwargs):
            from requests.exceptions import ConnectionError
            raise ConnectionError("ALL BAD")

    c = TestClient(default_server_user=True, requester_class=MyHttpRequester)
    c.save({"txt/conanfile.txt": "[requires]\npkg/0.1",
            "py/conanfile.py": GenConanfile().with_requires("pkg/0.1")})
    c.run(f"install {path}", assert_error=True)
    url = c.servers["default"].fake_url
    assert ("ERROR: Package 'pkg/0.1' not resolved: ALL BAD\n\n"
            f"Unable to connect to remote default={url}\n"
            "If a firewall, proxy or sandbox restricts network access, it must allow "
            f"{url[len('http://'):]}.\n"
            "If other remotes have the packages, disable this one with "
            "'conan remote disable default'.\n"
            "If the packages are already in the cache, use '-nr/--no-remote'.\n") in c.out


def test_connection_error_certificate():
    """ An invalid certificate means that the server answered, so there is no host to allow
    """
    class MyHttpRequester(TestRequester):
        def get(self, _, **kwargs):
            from requests.exceptions import SSLError
            raise SSLError("CERTIFICATE_VERIFY_FAILED")

    c = TestClient(default_server_user=True, requester_class=MyHttpRequester)
    c.run("install --requires=pkg/0.1", assert_error=True)
    assert ("ERROR: Package 'pkg/0.1' not resolved: CERTIFICATE_VERIFY_FAILED\n\n"
            f"Unable to connect to remote default={c.servers['default'].fake_url}\n"
            "If other remotes have the packages") in c.out
