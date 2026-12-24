import json
import os
import platform
import sys
import textwrap
from shutil import copy
from unittest import mock

import bottle
import pytest

from conan.internal.api.uploader import compress_files
from conan.internal.model.conf import ConfDefinition
from conan.internal.rest.conan_requester import ConanRequester
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.file_server import TestFileServer
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import TestClient
from conan.internal.util.files import save


def test_source_download_password():
    c = TestClient()
    file_server = TestFileServer()
    c.servers["file_server"] = file_server
    save(os.path.join(file_server.store, "myfile.txt"), "hello world!")

    server_url = file_server.fake_url

    conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from conan.tools.files import download, load
        class Pkg(ConanFile):
            def source(self):
                download(self, "{server_url}/basic-auth/myfile.txt", "myfile.txt")
                self.output.info(f"Content: {{load(self, 'myfile.txt')}}")
            """)
    c.save({"conanfile.py": conanfile})
    content = {"credentials": [{"url": server_url, "token": "password"}]}
    save(os.path.join(c.cache_folder, "source_credentials.json"), json.dumps(content))
    c.run("source .")
    assert "Content: hello world!" in c.out
    content = {"credentials": [{"url": server_url,
                                "user": "user", "password": "password"}]}
    save(os.path.join(c.cache_folder, "source_credentials.json"), json.dumps(content))
    c.run("source .")
    assert "Content: hello world!" in c.out

    content = {"credentials": [{"url": server_url, "token": "{{mytk}}"}]}
    content = "{% set mytk = 'password' %}\n" + json.dumps(content)
    save(os.path.join(c.cache_folder, "source_credentials.json"), content)
    c.run("source .")
    assert "Content: hello world!" in c.out

    # Errors loading file
    for invalid in ["",
                    "potato",
                    {"token": "mytoken"},
                    {},
                    {"url": server_url},
                    {"auth": {}},
                    {"user": "other", "password": "pass"}]:
        content = {"credentials": [invalid]}
        save(os.path.join(c.cache_folder, "source_credentials.json"), json.dumps(content))
        c.run("source .", assert_error=True)
        assert "Error loading 'source_credentials.json'" in c.out

    content = {"credentials": [{"url": server_url, "token": "mytoken2"}]}
    save(os.path.join(c.cache_folder, "source_credentials.json"), json.dumps(content))
    c.run("source .", assert_error=True)
    assert "ERROR: conanfile.py: Error in source() method, line 6" in c.out
    assert "Authentication" in c.out


def test_source_credentials_only_download():
    # https://github.com/conan-io/conan/issues/16396
    c = TestClient(default_server_user=True)
    url = c.servers["default"].fake_url

    content = {"credentials": [{"url": url, "token": "password stpaces"}]}
    save(os.path.join(c.cache_folder, "source_credentials.json"), json.dumps(content))

    c.save({"conanfile.py": GenConanfile("pkg", "0.1")})
    c.run("create .")
    # add_auth should never be called for regular upload/download
    with mock.patch("conan.internal.rest.conan_requester._SourceURLCredentials.add_auth", None):
        c.run("upload * -c -r=default")
        c.run("remove * -c")
        c.run("download pkg/0.1 -r=default")


def test_source_credentials_not_leaked_to_other_mirrors():
    # The credentials of a mirror were added to the recipe headers dict, and then sent to the
    # next mirrors, that might not be the same server
    c = TestClient()
    file_server = TestFileServer()
    c.servers["file_server"] = file_server
    save(os.path.join(file_server.store, "mirror2", "myfile.txt"), "hello world!")
    received = []

    @file_server.root_app.hook("before_request")
    def record_headers():
        received.append((bottle.request.path, bottle.request.headers.get("Authorization"),
                         bottle.request.headers.get("X-Custom")))

    server_url = file_server.fake_url
    conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from conan.tools.files import download
        class Pkg(ConanFile):
            def source(self):
                headers = {{"X-Custom": "value"}}
                download(self, ["{server_url}/mirror1/myfile.txt",
                                "{server_url}/mirror2/myfile.txt"], "myfile.txt",
                         headers=headers)
                self.output.info(f"Headers: {{headers}}")
            """)
    c.save({"conanfile.py": conanfile})
    content = {"credentials": [{"url": f"{server_url}/mirror1", "token": "mytoken"}]}
    save(os.path.join(c.cache_folder, "source_credentials.json"), json.dumps(content))
    c.run("source .")
    assert received == [("/mirror1/myfile.txt", "Bearer mytoken", "value"),
                        ("/mirror2/myfile.txt", None, "value")]
    # The recipe headers are not modified either
    assert "Headers: {'X-Custom': 'value'}" in c.out


def test_source_credentials_only_for_exact_origin():
    # Raw string prefix matching sent the credentials to lookalike hosts and to the real host in
    # URLs with userinfo
    cache_folder = temp_folder()
    content = {"credentials": [{"url": "https://repo.example.com", "token": "roottoken"},
                               {"url": "https://other.example.com/org/", "token": "orgtoken"},
                               {"url": "http://plain.example.com", "token": "plaintoken"},
                               {"url": "https://partial.example.com/org/repo-",
                                "token": "partialtoken"},
                               {"url": "partial", "token": "legacytoken"}]}
    save(os.path.join(cache_folder, "source_credentials.json"), json.dumps(content))

    mock_http_requester = mock.MagicMock()
    with mock.patch("conan.internal.rest.conan_requester.requests", mock_http_requester):
        requester = ConanRequester(ConfDefinition(), cache_folder)

        def auth(url):
            requester.get(url=url, source_credentials=True)
            return requester._http_requester.get.call_args[1]["headers"].get("Authorization")

        assert auth("https://repo.example.com") == "Bearer roottoken"
        assert auth("https://repo.example.com/") == "Bearer roottoken"
        assert auth("https://repo.example.com/path/file.tgz") == "Bearer roottoken"
        assert auth("https://repo.example.com:8443/path/file.tgz") == "Bearer roottoken"
        assert auth("https://other.example.com/org/file.tgz") == "Bearer orgtoken"
        assert auth("http://plain.example.com/file.tgz") == "Bearer plaintoken"
        # path prefixes are not required to end at a path segment, as always
        assert auth("https://partial.example.com/org/repo-1/file.tgz") == "Bearer partialtoken"
        assert auth("partial/file.tgz") == "Bearer legacytoken"

        assert auth("https://repo.example.com.attacker.test/file.tgz") is None
        assert auth("https://repo.example.com@attacker.test/file.tgz") is None
        assert auth("https://repo.example.com:pwd@attacker.test/file.tgz") is None
        assert auth("https://attacker.test/https://repo.example.com/file.tgz") is None
        assert auth("https://repo.example.com:8443@attacker.test/file.tgz") is None
        assert auth("https://repo.example.com:invalid/file.tgz") is None
        assert auth("http://repo.example.com/file.tgz") is None
        assert auth("https://plain.example.com/file.tgz") is None
        assert auth("https://other.example.com/other/org/file.tgz") is None
        assert auth("https://partial.example.com/org/other/file.tgz") is None


@pytest.mark.skipif(sys.version_info.minor < 12 or platform.system() == "Windows",
                    reason="Extraction filters only Python 3.12, using symlinks (not Windows)")
def test_blocked_malicius_tgz():
    folder = temp_folder()
    f = os.path.join(folder, "myfile.txt")
    save(f, "The contents")
    s = os.path.join(folder, "mylink.txt")
    os.symlink(f, s)
    tgz_path = compress_files({f: f, s: s}, "myfiles.tgz", dest_dir=folder)
    os.remove(f)

    conan_file = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.files import get
        class Pkg(ConanFile):
            name = "pkg"
            version = "0.1"
            def source(self):
                get(self, "http://fake_url/myfiles.tgz")
            """)
    client = TestClient()
    client.save({"conanfile.py": conan_file})

    with mock.patch("conan.tools.files.files.download") as mock_download:
        def download_zip(*args, **kwargs):  # noqa
            copy(tgz_path, os.getcwd())
        mock_download.side_effect = download_zip
        client.run("create . -c tools.files.unzip:filter=data", assert_error=True)
        assert "AbsoluteLinkError" in client.out
        client.save({"conanfile.py": conan_file.format("extract_filter='fully_trusted'")})
        client.run("create . ")  # Doesn't fail now
        # user conf has precedence
        client.save({"conanfile.py": conan_file.format("extract_filter='data'")})
        client.run("create . -c tools.files.unzip:filter=fully_trusted")  # Doesn't fail now
