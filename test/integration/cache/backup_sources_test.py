import json
import os
import textwrap
import uuid
from unittest import mock

import bottle
import pytest
from bottle import static_file, HTTPError, request
from webtest import TestApp

from conan.internal.errors import NotFoundException
from conan.errors import ConanException
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.file_server import TestFileServer
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import TestClient
from conan.internal.util.files import save, load, rmdir, mkdir, remove


class TestDownloadCacheBackupSources:
    def test_users_download_cache_summary(self):
        def custom_download(this, url, filepath, *args, **kwargs):  # noqa
            assert not url.startswith("http://myback")
            save(filepath, f"Hello, world!")

        with mock.patch("conan.internal.rest.file_downloader.FileDownloader.download",
                        custom_download):
            client = TestClient(default_server_user=True)
            tmp_folder = temp_folder()
            client.save_home(
                {"global.conf": f"core.sources:download_cache={tmp_folder}\n"
                                "core.sources:download_urls=['origin', 'http://myback']"})
            sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
            conanfile = textwrap.dedent(f"""
                from conan import ConanFile
                from conan.tools.files import download
                class Pkg(ConanFile):
                   def source(self):
                       download(self, "http://localhost:5000/myfile.txt", "myfile.txt",
                                sha256="{sha256}")
                """)
            client.save({"conanfile.py": conanfile})
            client.run("source .")

            assert 2 == len(os.listdir(os.path.join(tmp_folder, "s")))
            content = json.loads(load(os.path.join(tmp_folder, "s", sha256 + ".json")))
            assert "http://localhost:5000/myfile.txt" in content["references"]["unknown"]
            assert len(content["references"]["unknown"]) == 1

            conanfile = textwrap.dedent(f"""
                from conan import ConanFile
                from conan.tools.files import download
                class Pkg2(ConanFile):
                    name = "pkg"
                    version = "1.0"
                    def source(self):
                        download(self, "http://localhost.mirror:5000/myfile.txt", "myfile.txt",
                                 sha256="{sha256}")
                """)
            client.save({"conanfile.py": conanfile})
            client.run("source .")

            assert 2 == len(os.listdir(os.path.join(tmp_folder, "s")))
            content = json.loads(load(os.path.join(tmp_folder, "s", sha256 + ".json")))
            assert "http://localhost.mirror:5000/myfile.txt" in content["references"]["pkg/1.0"]
            assert len(content["references"]["pkg/1.0"]) == 1

            # Ensure the cache is working and we didn't break anything by modifying the summary
            client.run("source .")
            assert "Downloading file" not in client.out

            client.run("create . --user=barbarian")
            content = json.loads(load(os.path.join(tmp_folder, "s", sha256 + ".json")))
            assert content["references"]["pkg/1.0@barbarian"] == \
                   ["http://localhost.mirror:5000/myfile.txt"]

            client.run("create . --user=barbarian --channel=stable")
            content = json.loads(load(os.path.join(tmp_folder, "s", sha256 + ".json")))
            assert content["references"]["pkg/1.0@barbarian/stable"] == \
                   ["http://localhost.mirror:5000/myfile.txt"]

    @pytest.fixture(autouse=True)
    def _setup(self):
        self.client = TestClient(default_server_user=True)
        self.file_server = TestFileServer()
        self.client.servers["file_server"] = self.file_server
        self.download_cache_folder = temp_folder()

    def test_upload_sources_backup(self):
        http_server_base_folder_backups = os.path.join(self.file_server.store, "backups")
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")
        save(os.path.join(self.file_server.store, "mycompanystorage", "mycompanyfile.txt"),
             "Business stuff")
        save(os.path.join(http_server_base_folder_internet, "duplicated1.txt"), "I am duplicated #1")
        save(os.path.join(self.file_server.store, "mycompanystorage2", "duplicated2.txt"),
             "I am duplicated #2")

        hello_world_sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        mycompanyfile_sha256 = "7f1d5d6ae44eb93061b0e07661bd8cbac95a7c51fa204570bf7e24d877d4a224"
        duplicated1_sha256 = "744aca0436e2e355c285fa926a37997df488544589cec2260fc9db969a3c78df"
        duplicated2_sha256 = "66ba2ba05211da3b0b0cb0a08f18e1d9077e7321c2be27887371ec37fade376d"

        conanfile = textwrap.dedent(f"""
            from conan import ConanFile
            from conan.tools.files import download
            class Pkg2(ConanFile):
                name = "pkg"
                version = "1.0"
                def source(self):
                    download(self, "{self.file_server.fake_url}/internet/myfile.txt",
                            "myfile.txt",
                             sha256="{hello_world_sha256}")

                    download(self, "{self.file_server.fake_url}/mycompanystorage/mycompanyfile.txt",
                            "mycompanyfile.txt",
                             sha256="{mycompanyfile_sha256}")

                    download(self, ["{self.file_server.fake_url}/mycompanystorage/duplicated1.txt",
                                    "{self.file_server.fake_url}/internet/duplicated1.txt"],
                            "duplicated1.txt",
                            sha256="{duplicated1_sha256}")

                    download(self, ["{self.file_server.fake_url}/internet/duplicated1.txt"],
                            "duplicated1.txt",
                            sha256="{duplicated1_sha256}")

                    download(self, ["{self.file_server.fake_url}/mycompanystorage/duplicated2.txt",
                                    "{self.file_server.fake_url}/mycompanystorage2/duplicated2.txt"],
                            "duplicated2.txt",
                            sha256="{duplicated2_sha256}")

                    download(self, "{self.file_server.fake_url}/mycompanystorage2/duplicated2.txt",
                            "duplicated2.txt",
                            sha256="{duplicated2_sha256}")
            """)

        # Ensure that a None url is only warned about but no exception is thrown,
        # this is possible in CI systems that substitute an env var and fail to give it a value
        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=[None, 'origin', '{self.file_server.fake_url}/backups/']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backups/"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .", assert_error=True)
        assert "Incorrect 'core.sources:download_urls' contains invalid 'None'" in self.client.out

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['origin', '{self.file_server.fake_url}/backups/']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backups/\n"
                            f"core.sources:exclude_urls=['{self.file_server.fake_url}/mycompanystorage/', "
                            f"'{self.file_server.fake_url}/mycompanystorage2/']"})
        self.client.run("create .")

        self.client.run("upload * -c -r=default")

        # To test #15501 that it works even with extra files in the local cache
        extra_file_path = os.path.join(self.download_cache_folder, "s", "extrafile")
        save(extra_file_path, "Hello, world!")
        self.client.run("upload * -c -r=default", assert_error=True)
        assert "Missing metadata file for backup source" in self.client.out
        os.unlink(extra_file_path)

        server_contents = os.listdir(http_server_base_folder_backups)
        assert hello_world_sha256 in server_contents
        assert hello_world_sha256 + ".json" in server_contents
        # Its only url is excluded, should not be there
        assert mycompanyfile_sha256 not in server_contents
        assert mycompanyfile_sha256 + ".json" not in server_contents
        # It has an excluded url, but another that is not, it should be there
        assert duplicated1_sha256 in server_contents
        assert duplicated1_sha256 + ".json" in server_contents
        # All its urls are excluded, it shoud not be there
        assert duplicated2_sha256 not in server_contents
        assert duplicated2_sha256 + ".json" not in server_contents

        self.client.run("upload * -c -r=default")
        assert "already in server, skipping upload" in self.client.out

        # Clear de local cache
        rmdir(self.download_cache_folder)
        mkdir(self.download_cache_folder)
        # Everything the same, but try to download from backup first
        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backups/', 'origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backups/\n"
                            f"core.sources:exclude_urls=['{self.file_server.fake_url}/mycompanystorage/', '{self.file_server.fake_url}/mycompanystorage2/']"})
        self.client.run("source .")

        assert (f"Sources for {self.file_server.fake_url}/internet/myfile.txt found in "
                f"remote backup") in self.client.out
        assert (f"Sources for {self.file_server.fake_url}/mycompanystorage/mycompanyfile.txt not "
                f"found in remote backup {self.file_server.fake_url}/backups/") in self.client.out

        # Ensure defaults backup folder works if it's not set in global.conf
        # (The rest is needed to exercise the rest of the code)
        self.client.save_home(
            {"global.conf": f"core.sources:download_urls=['{self.file_server.fake_url}/backups/', 'origin']\n"
                            f"core.sources:exclude_urls=['{self.file_server.fake_url}/mycompanystorage/', '{self.file_server.fake_url}/mycompanystorage2/']"})
        self.client.run("source .")
        assert (f"Sources for {self.file_server.fake_url}/internet/myfile.txt found in "
                f"remote backup") in self.client.out
        assert (f"Sources for {self.file_server.fake_url}/mycompanystorage/mycompanyfile.txt not "
                f"found in remote backup {self.file_server.fake_url}/backups/") in self.client.out

    def test_unknown_handling(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        conanfile = textwrap.dedent(f"""
                            from conan import ConanFile
                            from conan.tools.files import download
                            class Pkg2(ConanFile):
                                name = "pkg"
                                def source(self):
                                    download(self, "{self.file_server.fake_url}/internet/myfile.txt",
                                             "myfile.txt",
                                             sha256="{sha256}")
                            """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backups/"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("source .")
        json_path = os.path.join(self.download_cache_folder, "s", sha256 + ".json")
        contents = json.loads(load(json_path))
        assert "unknown" in contents["references"]

        s_folder = os.path.join(self.download_cache_folder, "s")
        assert len(os.listdir(s_folder)) == 2

        self.client.run("export . --version=1.0")
        self.client.run("upload * -c -r=default")
        assert "No backup sources files to upload" in self.client.out

        self.client.run("cache clean --backup-sources")
        assert len(os.listdir(s_folder)) == 0

    def test_download_origin_first(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        conanfile = textwrap.dedent(f"""
                    from conan import ConanFile
                    from conan.tools.files import download
                    class Pkg2(ConanFile):
                        name = "pkg"
                        version = "1.0"
                        def source(self):
                            download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                                     sha256="{sha256}")
                    """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['origin', '{self.file_server.fake_url}/backup/']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup/"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .")
        self.client.run("upload * -c -r=default")

        rmdir(self.download_cache_folder)

        self.client.run("source .")
        assert (f"Sources correctly downloaded from "
                f"{self.file_server.fake_url}/internet/myfile.txt") in self.client.out
        self.client.run("source .")
        assert (f"Source {self.file_server.fake_url}/internet/myfile.txt retrieved from "
                f"local download cache") in self.client.out

    def test_download_origin_last(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        conanfile = textwrap.dedent(f"""
                    from conan import ConanFile
                    from conan.tools.files import download
                    class Pkg2(ConanFile):
                        name = "pkg"
                        version = "1.0"
                        def source(self):
                            download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                                     sha256="{sha256}")
                    """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backup', 'origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create . -vv")
        assert (f"WARN: Sources for {self.file_server.fake_url}/internet/myfile.txt not found "
                f"in remote backup {self.file_server.fake_url}/backup/") in self.client.out
        # Downloaded into the download cache (named with its sha256), from the origin url
        assert (f"/s/{sha256} from {self.file_server.fake_url}/internet/myfile.txt"
                in self.client.out.replace("\\", "/"))
        self.client.run("upload * -c -r=default")

        rmdir(self.download_cache_folder)

        self.client.run("source .")
        assert (f"Sources for {self.file_server.fake_url}/internet/myfile.txt found in "
                f"remote backup") in self.client.out
        self.client.run("source .")
        assert (f"Source {self.file_server.fake_url}/internet/myfile.txt retrieved from local "
                f"download cache") in self.client.out

    def test_sources_backup_server_error_500(self):
        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="unused")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/internal_error/', "
                            f"'{self.file_server.fake_url}/unused/']\n"})
        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .", assert_error=True)
        assert "ConanException: Error 500 downloading file" in self.client.out

    def test_sources_backup_server_not_found(self):
        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="unused")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.download:retry=0\n"
                            f"core.sources:download_urls=['error_server', 'origin']\n"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .", assert_error=True)
        assert "ConanException: Error downloading file" in self.client.out

    def test_upload_sources_backup_creds_needed(self):
        client = TestClient(default_server_user=True)
        download_cache_folder = temp_folder()
        http_server_base_folder_backups = temp_folder()
        http_server_base_folder_internet = temp_folder()

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        class TestFileServer2:

            def __init__(self):
                self.fake_url = "http://fake%s.com" % str(uuid.uuid4()).replace("-", "")
                self.root_app = bottle.Bottle()
                self.app = TestApp(self.root_app)
                self._attach_to(self.root_app)

            @staticmethod
            def _attach_to(app):
                def valid_auth(token):
                    auth = request.headers.get("Authorization")
                    if auth == f"Bearer {token}":
                        return
                    return HTTPError(401, "Authentication required")

                @app.route("/internet/<file>", method=["GET"])
                def get_internet_file(file):
                    return static_file(file, http_server_base_folder_internet)

                @app.route("/downloader/<file>", method=["GET"])
                def get_file(file):
                    ret = valid_auth("mytoken")
                    return ret or static_file(file, http_server_base_folder_backups)

                @app.route("/uploader/<file>", method=["PUT"])
                def put_file(file):
                    ret = valid_auth("myuploadtoken")
                    if ret:
                        return ret
                    dest = os.path.join(http_server_base_folder_backups, file)
                    with open(dest, 'wb') as f:
                        f.write(request.body.read())

        http_server = TestFileServer2()
        client.servers["file_server"] = http_server

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        conanfile = textwrap.dedent(f"""
            from conan import ConanFile
            from conan.tools.files import download, load
            class Pkg2(ConanFile):
                name = "pkg"
                version = "1.0"
                def source(self):
                    download(self, "{http_server.fake_url}/internet/myfile.txt", "myfile.txt",
                             sha256="{sha256}")
                    self.output.info(f"CONTENT: {{load(self, 'myfile.txt')}}")
            """)

        client.save_home(
            {"global.conf": f"core.sources:download_cache={download_cache_folder}\n"
                            f"core.sources:download_urls=['{http_server.fake_url}/downloader/', 'origin']\n"
                            f"core.sources:upload_url={http_server.fake_url}/uploader/"})

        client.save({"conanfile.py": conanfile})
        client.run("create .", assert_error=True)
        assert f"ConanException: Authentication to source backup server '{http_server.fake_url}" \
               f"/downloader/' failed" in client.out
        content = {"credentials": [
            {"url": f"{http_server.fake_url}", "token": "mytoken"}
        ]}
        save(os.path.join(client.cache_folder, "source_credentials.json"), json.dumps(content))

        client.run("create .")
        assert "CONTENT: Hello, world!" in client.out
        client.run("upload * -c -r=default", assert_error=True)
        assert f"Authentication to source backup server '{http_server.fake_url}" \
               f"/uploader/' failed" in client.out
        content = {"credentials": [
            {"url": f"{http_server.fake_url}", "token": "myuploadtoken"}
        ]}
        # Now use the correct UPLOAD token
        save(os.path.join(client.cache_folder, "source_credentials.json"), json.dumps(content))
        client.run("upload * -c -r=default --force")  # need --force to guarantee cached updated

        server_contents = os.listdir(http_server_base_folder_backups)
        assert sha256 in server_contents
        assert sha256 + ".json" in server_contents

        client.run("upload * -c -r=default")
        assert "already in server, skipping upload" in client.out

        content = {"credentials": [
            {"url": f"{http_server.fake_url}", "token": "mytoken"}
        ]}

        save(os.path.join(client.cache_folder, "source_credentials.json"), json.dumps(content))
        rmdir(download_cache_folder)

        # Remove the "remote" myfile.txt so if it raises
        # we know it tried to download the original source
        os.remove(os.path.join(http_server_base_folder_internet, "myfile.txt"))

        client.run("source .")
        assert f"Sources for {http_server.fake_url}/internet/myfile.txt found in remote backup" in client.out
        assert "CONTENT: Hello, world!" in client.out
        client.run("source .")
        assert f"Source {http_server.fake_url}/internet/myfile.txt retrieved from local download cache" in client.out
        assert "CONTENT: Hello, world!" in client.out

    def test_download_sources_multiurl(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")
        http_server_base_folder_backup = os.path.join(self.file_server.store, "backup")
        http_server_base_folder_downloader = os.path.join(self.file_server.store, "downloader")

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")
        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"

        conanfile = textwrap.dedent(f"""
            from conan import ConanFile
            from conan.tools.files import download
            class Pkg2(ConanFile):
                name = "pkg"
                version = "1.0"
                def source(self):
                    download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                             sha256="{sha256}")
            """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup/\n"
                            f"core.sources:download_urls=['origin', '{self.file_server.fake_url}/downloader/', "
                            f"'{self.file_server.fake_url}/backup/']"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .")
        self.client.run("upload * -c -r=default")
        # We upload files to second backup,
        # to ensure that the first one gets skipped in the list but finds in the second one
        server_contents = os.listdir(http_server_base_folder_backup)
        assert sha256 in server_contents
        assert sha256 + ".json" in server_contents

        rmdir(self.download_cache_folder)
        # Remove the "remote" myfile.txt so if it raises
        # we know it tried to download the original source
        remove(os.path.join(http_server_base_folder_internet, "myfile.txt"))

        self.client.run("source .")
        assert (f"Sources for {self.file_server.fake_url}/internet/myfile.txt found in remote "
                f"backup {self.file_server.fake_url}/backup/") in self.client.out

        # And if the first one has them, prefer it before others in the list
        save(os.path.join(http_server_base_folder_downloader, sha256),
             load(os.path.join(http_server_base_folder_backup, sha256)))
        save(os.path.join(http_server_base_folder_downloader, sha256 + ".json"),
             load(os.path.join(http_server_base_folder_backup, sha256 + ".json")))
        rmdir(self.download_cache_folder)
        self.client.run("source .")
        assert (f"Sources for {self.file_server.fake_url}/internet/myfile.txt found in remote "
                f"backup {self.file_server.fake_url}/downloader/") in self.client.out

    def test_list_urls_miss(self):
        def custom_download(this, url, *args, **kwargs):  # noqa
            raise NotFoundException()

        with mock.patch("conan.internal.rest.file_downloader.FileDownloader.download",
                        custom_download):
            client = TestClient(default_server_user=True)
            download_cache_folder = temp_folder()

            sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"

            conanfile = textwrap.dedent(f"""
                from conan import ConanFile
                from conan.tools.files import download
                class Pkg2(ConanFile):
                    name = "pkg"
                    version = "1.0"
                    def source(self):
                        download(self, "http://fake/myfile.txt", "myfile.txt", sha256="{sha256}")
                """)

            client.save_home(
                {"global.conf": f"core.sources:download_cache={download_cache_folder}\n"
                                f"core.sources:download_urls=['origin', 'http://extrafake/']\n"})
            client.save({"conanfile.py": conanfile})
            client.run("source .", assert_error=True)
            assert "WARN: Sources for http://fake/myfile.txt failed in 'origin'" in client.out
            assert "Checking backup" in client.out
            assert "NotFoundException: Sources for http://fake/myfile.txt " \
                   "not found in remote backup http://extrafake/" in client.out

    def test_ok_when_origin_breaks_midway_list(self):
        http_server_base_folder_backup2 = os.path.join(self.file_server.store, "backup2")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_backup2, sha256), "Hello, world!")
        save(os.path.join(http_server_base_folder_backup2, sha256 + ".json"), '{"references": {}}')

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{self.file_server.fake_url}/internal_error/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": "tools.files.download:retry=0\n"
                            f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/empty/', "
                            f"'origin', '{self.file_server.fake_url}/backup2/']\n"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .")
        assert (f"Sources for {self.file_server.fake_url}/internal_error/myfile.txt "
                f"found in remote backup {self.file_server.fake_url}/backup2/") in self.client.out

    def test_ok_when_origin_authorization_error(self):
        client = TestClient(default_server_user=True)
        download_cache_folder = temp_folder()
        http_server_base_folder_backup1 = temp_folder()
        http_server_base_folder_backup2 = temp_folder()

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_backup2, sha256), "Hello, world!")
        save(os.path.join(http_server_base_folder_backup2, sha256 + ".json"), '{"references": {}}')

        class TestFileServer2:

            def __init__(self, store=None):
                self.store = store or temp_folder(path_with_spaces=False)
                mkdir(self.store)
                self.fake_url = "http://fake%s.com" % str(uuid.uuid4()).replace("-", "")
                self.root_app = bottle.Bottle()
                self.app = TestApp(self.root_app)
                self._attach_to(self.root_app, self.store)

            @staticmethod
            def _attach_to(app, store):  # noqa
                @app.route("/downloader1/<file>", method=["GET"])
                def get_file(file):
                    return static_file(file, http_server_base_folder_backup1)

                @app.route("/downloader1/<file>", method=["PUT"])
                def put_file(file):
                    if file in os.listdir(http_server_base_folder_backup1):
                        return HTTPError(401, "You Are Not Allowed Here")
                    dest = os.path.join(http_server_base_folder_backup1, file)
                    with open(dest, 'wb') as f:
                        f.write(request.body.read())

                @app.route("/downloader2/<file>", method=["GET"])
                def get_file_2(file):
                    return static_file(file, http_server_base_folder_backup2)

        http_server = TestFileServer2()
        client.servers["file_server"] = http_server

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{http_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)
        client.save_home({"global.conf": f"core.sources:download_cache={download_cache_folder}\n"
                          f"core.sources:download_urls=['{http_server.fake_url}/downloader1/', "
                          f"'origin', '{http_server.fake_url}/downloader2/']\n"
                          f"core.sources:upload_url={http_server.fake_url}/downloader1/\n"
                          "core.upload:retry=0\ncore.download:retry=0"})

        client.save({"conanfile.py": conanfile})
        client.run("create .")
        assert (f"Sources for {http_server.fake_url}/internet/myfile.txt found in remote"
                f" backup {http_server.fake_url}/downloader2/") in client.out
        # TODO: Check better message with Authentication error message
        assert "failed in 'origin'" in client.out

        # Now try to upload once to the first backup server. It's configured so
        # it has write permissions but no overwrite
        client.run("upload * -c -r=default")
        upload_server_contents = os.listdir(http_server_base_folder_backup1)
        assert sha256 in upload_server_contents
        assert sha256 + ".json" in upload_server_contents

        client.run("remove * -c -r=default")

        client.run("upload * -c -r=default")
        assert f"Could not update summary '{sha256}.json' in backup sources server" in client.out

    def test_ok_when_origin_bad_sha256(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")
        http_server_base_folder_backup2 = os.path.join(self.file_server.store, "backup2")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        # This file's sha is not the one in the line above
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Bye, world!")
        save(os.path.join(http_server_base_folder_backup2, sha256), "Hello, world!")
        save(os.path.join(http_server_base_folder_backup2, sha256 + ".json"), '{"references": {}}')

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backup1/', "
                            f"'origin', '{self.file_server.fake_url}/backup2/']\n"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("create .")
        assert (f"Sources for {self.file_server.fake_url}/internet/myfile.txt found in remote "
                f"backup {self.file_server.fake_url}/backup2/") in self.client.out
        assert "sha256 hash failed for" in self.client.out

    def test_export_then_upload_workflow(self):
        mkdir(os.path.join(self.download_cache_folder, "s"))

        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")
        http_server_base_folder_backup = os.path.join(self.file_server.store, "backup")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backup/', 'origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup/"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("export .")
        self.client.run("upload * -c -r=default")
        # This used to crash because we were trying to list a missing dir if only exports were made
        assert "[Errno 2] No such file or directory" not in self.client.out
        self.client.run("create .")
        self.client.run("upload * -c -r=default")
        assert sha256 in os.listdir(http_server_base_folder_backup)
        self.client.run("cache clean * -bs")
        backups = os.listdir(os.path.join(self.download_cache_folder, "s"))
        assert len(backups) == 0

    def test_export_then_upload_recipe_only_workflow(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               name = "pkg"
               version = "1.0"
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backup/', 'origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup/"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("export .")
        exported_rev = self.client.exported_recipe_revision()
        self.client.run("upload * --only-recipe -c -r=default")
        # This second run used to crash because we thought there would be some packages always
        self.client.run("upload * --only-recipe -c -r=default")
        # Ensure we are testing for an already uploaded recipe
        assert f"Recipe 'pkg/1.0#{exported_rev}' already in server, skipping upload" in self.client.out

    @pytest.mark.parametrize("unknown", [True, False])
    def test_source_then_upload_workflow(self, unknown):
        mkdir(os.path.join(self.download_cache_folder, "s"))

        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")
        http_server_base_folder_backup = os.path.join(self.file_server.store, "backup")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backup/', 'origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup/"})

        self.client.save({"conanfile.py": conanfile})
        ref_args = "" if unknown else "--name foo --version 1.0"
        reference_key = "unknown" if unknown else "foo/1.0"
        self.client.run(f"source . {ref_args}")
        content = json.loads(load(os.path.join(self.download_cache_folder, "s", sha256 + ".json")))
        assert len(content["references"][reference_key]) == 1

        self.client.run("cache backup-upload")
        # This used to crash because we were trying to list a missing dir if only exports were made
        assert "[Errno 2] No such file or directory" not in self.client.out
        assert sha256 in os.listdir(http_server_base_folder_backup)

    def test_backup_source_corrupted_download_handling(self):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}"})

        self.client.save({"conanfile.py": conanfile})
        self.client.run("source .")

        # Now simulate a dirty download, the file is there but the sha256 is wrong
        save(os.path.join(self.download_cache_folder, "s", sha256), "Bye bye, world!")

        # Now try to source again, it should eat it up
        self.client.run("source .")

    @pytest.mark.parametrize("exception", [Exception, ConanException])
    @pytest.mark.parametrize("upload", [True, False])
    def test_backup_source_dirty_download_handle(self, exception, upload):
        def custom_download(this, *args, **kwargs): # noqa
            raise exception()

        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"tools.files.download:retry=0"})

        self.client.save({"conanfile.py": conanfile})

        with mock.patch("conan.internal.rest.file_downloader.FileDownloader._download_file",
                        custom_download):
            self.client.run("source .", assert_error=True)
            # The mock does not actually download a file, let's add it for the test
            save(os.path.join(self.download_cache_folder, "s", sha256), "__corrupted download__")
            # Check that the dirty file was not removed.
            # This check should go away once we refactor dirty handling
            assert os.path.exists(os.path.join(self.download_cache_folder, "s", f"{sha256}.dirty"))

        if upload:
            self.client.run("cache backup-upload")
        else:
            self.client.run("source .")
        assert f"{sha256} is dirty, removing it" in self.client.out

    @pytest.mark.parametrize("exception", [Exception, ConanException])
    def test_backup_source_upload_when_dirty(self, exception):
        def custom_download(this, *args, **kwargs):  # noqa
            raise exception()

        mkdir(os.path.join(self.download_cache_folder, "s"))
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")

        conanfile = textwrap.dedent(f"""
           from conan import ConanFile
           from conan.tools.files import download
           class Pkg2(ConanFile):
               def source(self):
                   download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                            sha256="{sha256}")
           """)

        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            "tools.files.download:retry=0\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backup/\n"})

        self.client.save({"conanfile.py": conanfile})
        with mock.patch("conan.internal.rest.file_downloader.FileDownloader._download_file",
                        custom_download):
            self.client.run("source .", assert_error=True)

        # A .dirty file was created, now try to source again,
        # it should detect the dirty download and clean it, but not re-source it
        self.client.run("export . --name=pkg2 --version=1.0")
        self.client.run("upload * -c -r=default")
        assert "No backup sources files to upload" in self.client.out
        assert sha256 + ".dirty" not in os.listdir(os.path.join(self.download_cache_folder, "s"))

    def test_absolute_core_sources_conf(self):
        client = TestClient()
        client.save_home(
            {"global.conf": f"core.sources:download_cache=relative\n"
                            "core.sources:download_urls=['origin']"})
        conanfile = textwrap.dedent(f"""
                        from conan import ConanFile
                        from conan.tools.files import download
                        class Pkg(ConanFile):
                           def source(self):
                               download(self, "badbad", "myfile.txt", sha256="sha256")
                        """)
        client.save({"conanfile.py": conanfile})
        client.run("source .", assert_error=True)
        assert "core.sources:download_cache must be an absolute path" in client.out

    @pytest.mark.parametrize("download_cache", [True, False])
    @pytest.mark.parametrize("download_urls", [True, False])
    def test_download_no_sha_no_backup(self, download_cache, download_urls):
        http_server_base_folder_internet = os.path.join(self.file_server.store, "internet")

        save(os.path.join(http_server_base_folder_internet, "myfile.txt"), "Hello, world!")
        save(os.path.join(self.file_server.store, "mycompanystorage", "mycompanyfile.txt"),
             "Business stuff")
        download_cache_line = f"core.sources:download_cache={self.download_cache_folder}\n" if download_cache else ""
        download_urls_line = f"core.sources:download_urls=['{self.file_server.fake_url}', 'origin']\n" if download_urls else ""
        self.client.save_home({"global.conf": download_cache_line + download_urls_line})
        conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from conan.tools.files import download
        class Pkg(ConanFile):
            def source(self):
                download(self, "{self.file_server.fake_url}/mycompanystorage/mycompanyfile.txt", "myfile.txt")
        """)
        self.client.save({"conanfile.py": conanfile})
        self.client.run("source")
        if download_cache or download_urls:
            assert "Cannot cache download() without sha256 checksum" in self.client.out
        assert "risk_sha256: download() without sha256 checksum" in self.client.out
        assert f"Sources correctly downloaded from {self.file_server.fake_url}" in self.client.out
        assert "myfile.txt" in os.listdir(self.client.current_folder)
        assert len(os.listdir(self.download_cache_folder)) == 0

    def test_download_no_sha_warnings_as_errors(self):
        save(os.path.join(self.file_server.store, "internet", "myfile.txt"), "Hello, world!")
        conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from conan.tools.files import download
        class Pkg(ConanFile):
            def source(self):
                download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt")
        """)
        self.client.save_home({"global.conf": "core:warnings_as_errors=['risk_sha256']\n"})
        self.client.save({"conanfile.py": conanfile})
        self.client.run("source .", assert_error=True)
        assert "risk_sha256: download() without sha256 checksum" in self.client.out
        assert "myfile.txt" not in os.listdir(self.client.current_folder)

    def test_download_with_sha_no_warning(self):
        save(os.path.join(self.file_server.store, "internet", "myfile.txt"), "Hello, world!")
        sha = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from conan.tools.files import download
        class Pkg(ConanFile):
            def source(self):
                download(self, "{self.file_server.fake_url}/internet/myfile.txt", "myfile.txt",
                         sha256="{sha}")
        """)
        self.client.save({"conanfile.py": conanfile})
        self.client.run("source .")
        assert "risk_sha256" not in self.client.out
        assert "myfile.txt" in os.listdir(self.client.current_folder)

    def test_download_no_sha_file_url_no_warning(self):
        local = os.path.join(self.client.current_folder, "local.txt").replace("\\", "/")
        save(local, "Hello, world!")
        url = f"file:///{local}" if not local.startswith("/") else f"file://{local}"
        self.client.save_home({"global.conf":
                               f"core.sources:download_cache={self.download_cache_folder}\n"
                               "core:warnings_as_errors=['risk_sha256']\n"})
        conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from conan.tools.files import download
        class Pkg(ConanFile):
            def source(self):
                download(self, "{url}", "myfile.txt")
        """)
        self.client.save({"conanfile.py": conanfile})
        self.client.run("source .")
        assert "risk_sha256" not in self.client.out
        assert "Cannot cache download() without sha256 checksum" in self.client.out
        assert "myfile.txt" in os.listdir(self.client.current_folder)

    def test_backup_sources_unlisted_url_same_sha_warns(self):
        """New URL(s) with no overlap vs summary JSON for the same cached SHA256 emit a warning once."""
        warn = "not listed in backup-sources metadata"
        d = os.path.join(self.file_server.store, "internet")
        sha = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(d, "upstream_a.txt"), "Hello, world!")
        save(os.path.join(d, "upstream_b.txt"), "Hello, world!")
        url_a = f"{self.file_server.fake_url}/internet/upstream_a.txt"
        url_b = f"{self.file_server.fake_url}/internet/upstream_b.txt"

        self.client.save_home({"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"})
        dl_import = "from conan.tools.files import download"
        self.client.save({"conanfile.py": GenConanfile("pkg", "1.0").with_import(dl_import).with_source(
            f'download(self, "{url_a}", "src.tgz", sha256="{sha}")')})
        self.client.run("source")
        assert warn not in self.client.out

        self.client.save({"conanfile.py": GenConanfile("pkg", "1.1").with_import(dl_import).with_source(
            f'download(self, "{url_b}", "src.tgz", sha256="{sha}")')})
        self.client.run("source")
        assert warn in self.client.out
        self.client.run("source")
        assert warn not in self.client.out

        meta = json.loads(load(os.path.join(self.download_cache_folder, "s", sha + ".json")))
        assert url_a in meta["references"]["pkg/1.0"]
        assert url_b in meta["references"]["pkg/1.1"]

    def test_backup_sources_empty_missing_summary_json_uses_cached_blob(self):
        """Not having a backup-sources ``.json`` must not prevent reusing the cached blob on a second ``source``"""
        d = os.path.join(self.file_server.store, "internet")
        sha = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(d, "myfile.txt"), "Hello, world!")
        url = f"{self.file_server.fake_url}/internet/myfile.txt"

        self.client.save_home({"global.conf": "core.sources:download_urls=['origin']\n"})
        dl_import = "from conan.tools.files import download"
        self.client.save({"conanfile.py": GenConanfile("pkg", "1.0").with_import(dl_import).with_source(
            f'download(self, "{url}", "src.tgz", sha256="{sha}")')})
        self.client.run("source")

        summary_json = os.path.join(self.client.cache_folder, "sources", "s", sha + ".json")

        # Empty the references in the summary JSON to simulate a missing or corrupted summary, but keep the cached blob
        with open(summary_json, "w") as f:
            json.dump({"references": {}}, f)
        self.client.run("source")
        assert "retrieved from local download cache" in self.client.out

        # Remove the summary JSON entirely, it should still reuse the cached blob because the URL and SHA256 are the same
        os.remove(summary_json)
        self.client.run("source")
        assert "retrieved from local download cache" in self.client.out

    def test_backup_sources_unlisted_url_wrong_content_checksum_error(self):
        """New URL vs summary triggers re-download; wrong bytes vs declared SHA256 fail checksum."""
        warn = "not listed in backup-sources metadata"
        d = os.path.join(self.file_server.store, "internet")
        sha = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        save(os.path.join(d, "upstream_a.txt"), "Hello, world!")
        save(os.path.join(d, "upstream_bad.txt"), "Wrong tarball contents")
        url_a = f"{self.file_server.fake_url}/internet/upstream_a.txt"
        url_bad = f"{self.file_server.fake_url}/internet/upstream_bad.txt"

        self.client.save_home({"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"})
        dl_import = "from conan.tools.files import download"
        self.client.save({"conanfile.py": GenConanfile("pkg", "1.0").with_import(dl_import).with_source(
            f'download(self, "{url_a}", "src.tgz", sha256="{sha}")')})
        self.client.run("source")
        summary_json = os.path.join(self.download_cache_folder, "s", sha + ".json")
        meta_after_first = json.loads(load(summary_json))

        self.client.save({"conanfile.py": GenConanfile("pkg", "1.1").with_import(dl_import).with_source(
            f'download(self, "{url_bad}", "src.tgz", sha256="{sha}")')})
        self.client.run("source", assert_error=True)
        assert warn in self.client.out
        assert "sha256 hash failed" in self.client.out
        assert json.loads(load(summary_json)) == meta_after_first

    def test_backup_sources_origin_urls_header(self):
        received = []

        @self.file_server.root_app.hook("before_request")
        def record_origin_urls():
            received.append((request.path, request.headers.get("X-Conan-Origin-Urls")))

        save(os.path.join(self.file_server.store, "internet", "myfile.txt"), "Hello, world!")
        sha256 = "315f5bdb76d078c43b8ac0064e4a0164612b1fce77c869345bfc94c75894edd3"
        origin_url = f"{self.file_server.fake_url}/internet/myfile.txt"
        mirror_url = "http://mirror.other/my file,v1.txt?a=b"

        conanfile = textwrap.dedent("""
            from conan import ConanFile
            from conan.tools.files import download
            class Pkg(ConanFile):
                name = "pkg"
                version = "1.0"
                def source(self):
                    download(self, %s, "myfile.txt", sha256="%s")
            """)
        self.client.save_home(
            {"global.conf": f"core.sources:download_cache={self.download_cache_folder}\n"
                            f"core.sources:download_urls=['{self.file_server.fake_url}/backups/', "
                            f"'origin']\n"
                            f"core.sources:upload_url={self.file_server.fake_url}/backups/"})

        # A None url (e.g. from an unset env-var) is skipped, as the origin download does
        self.client.save({"conanfile.py": conanfile % ([None, origin_url, mirror_url], sha256)})
        self.client.run("create .")
        assert "Could not download from the URL None" in self.client.out
        # Not in the backup yet: the backup gets all the escaped urls, the origin gets none
        assert received == [
            (f"/backups/{sha256}", json.dumps([None, origin_url, mirror_url])),
            ('/internet/myfile.txt', None)
        ]
        self.client.run("upload * -c -r=default")
        rmdir(self.download_cache_folder)
        received.clear()

        # A single url (not a list) also works, and the .json metadata download doesn't get it
        self.client.save({"conanfile.py": conanfile % (repr(origin_url), sha256)})
        self.client.run("source .")
        assert f"Sources for {origin_url} found in remote backup" in self.client.out
        assert received == [
            (f"/backups/{sha256}", json.dumps([origin_url])),
            (f"/backups/{sha256}.json", None)
        ]
