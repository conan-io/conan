import json
import os
import platform
import stat
import textwrap

import pytest

from conan.internal.model.manifest import FileTreeManifest
from conan.api.model import RecipeReference
from conan.internal.paths import CONANFILE, CONAN_MANIFEST
from conan.test.utils.tools import TestClient, GenConanfile
from conan.internal.util.files import load, save


class TestExportSettings:

    def test_export_without_full_reference(self):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile()})
        client.run("export . --user=lasote --channel=stable", assert_error=True)
        assert ("ERROR: conanfile didn't specify name. Define 'name' in the recipe or pass it with "
                "'--name=<name>' to 'conan create', 'conan export' or 'conan export-pkg'.\n"
                ) in client.out

        client.save({"conanfile.py": GenConanfile("lib")})
        client.run("export . --user=lasote --channel=stable", assert_error=True)
        assert ("ERROR: conanfile didn't specify version. Define 'version' in the recipe or pass "
                "it with '--version=<version>' to 'conan create', 'conan export' or "
                "'conan export-pkg'.\n") in client.out

        client.save({"conanfile.py": GenConanfile()})
        client.run("export . --name=lib --version=1.0 --user=lasote --channel=channel")
        assert "Exported: lib/1.0@lasote/channel" in client.out

        client.save({"conanfile.py": GenConanfile("lib", "1.0")})
        client.run("export . --user=lasote")
        assert "Exported: lib/1.0@lasote" in client.out
        client.run("export . --channel=channel", assert_error=True)
        assert "Can't specify channel 'channel' without user" in client.out

        client.save({"conanfile.py": GenConanfile("lib", "1.0").with_class_attribute('channel = "channel"')})
        client.run("export .", assert_error=True)
        assert "Can't specify channel 'channel' without user" in client.out

        client.run("export . --user=user")
        assert "Exported: lib/1.0@user/channel" in client.out

        client.save({"conanfile.py": GenConanfile("lib", "1.0").with_class_attribute('user = "user"')})
        client.run("export .")
        assert "Exported: lib/1.0@user" in client.out
        client.run("export . --channel=channel")
        assert "Exported: lib/1.0@user/channel" in client.out

    def test_export_read_only(self):
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            class TestConan(ConanFile):
                name = "hello"
                version = "1.2"
                exports = "file1.txt"
                exports_sources = "file2.txt"
            """)
        client.save({CONANFILE: conanfile,
                     "file1.txt": "",
                     "file2.txt": ""})
        mode1 = os.stat(os.path.join(client.current_folder, "file1.txt")).st_mode
        mode2 = os.stat(os.path.join(client.current_folder, "file2.txt")).st_mode
        os.chmod(os.path.join(client.current_folder, "file1.txt"), mode1 & ~stat.S_IWRITE)
        os.chmod(os.path.join(client.current_folder, "file2.txt"), mode2 & ~stat.S_IWRITE)

        client.run("export . --user=lasote --channel=stable")

        layout = client.exported_layout()
        export_path = layout.export()
        export_src_path = layout.export_sources()

        assert load(os.path.join(export_path, "file1.txt")) == ""
        assert load(os.path.join(export_src_path, "file2.txt")) == ""
        with pytest.raises(IOError):
            save(os.path.join(export_path, "file1.txt"), "")
        with pytest.raises(IOError):
            save(os.path.join(export_src_path, "file2.txt"), "")

        os.chmod(os.path.join(client.current_folder, "file1.txt"), mode1 | stat.S_IWRITE)
        os.chmod(os.path.join(client.current_folder, "file2.txt"), mode2 | stat.S_IWRITE)
        client.save({CONANFILE: conanfile,
                     "file1.txt": "file1",
                     "file2.txt": "file2"})
        client.run("export . --user=lasote --channel=stable")

        layout = client.exported_layout()
        export_path = layout.export()
        export_src_path = layout.export_sources()

        assert load(os.path.join(export_path, "file1.txt")) == "file1"
        assert load(os.path.join(export_src_path, "file2.txt")) == "file2"
        client.run("install --requires=hello/1.2@lasote/stable --build=missing")
        assert "Package step for hello/1.2@lasote/stable:" in client.out

        client.save({CONANFILE: conanfile,
                     "file1.txt": "",
                     "file2.txt": ""})
        os.chmod(os.path.join(client.current_folder, "file1.txt"), mode1 & ~stat.S_IWRITE)
        os.chmod(os.path.join(client.current_folder, "file2.txt"), mode2 & ~stat.S_IWRITE)
        client.run("export . --user=lasote --channel=stable")

        layout = client.exported_layout()
        export_path = layout.export()
        export_src_path = layout.export_sources()

        assert load(os.path.join(export_path, "file1.txt")) == ""
        assert load(os.path.join(export_src_path, "file2.txt")) == ""
        client.run("install --requires=hello/1.2@lasote/stable --build=hello*")
        assert "Package step for hello/1.2@lasote/stable:" in client.out

    def test_code_parent(self):
        # when referencing the parent, the relative folder "sibling" will be kept
        base = """
import os
from conan import ConanFile
from conan.tools.files import copy
class TestConan(ConanFile):
    name = "hello"
    version = "1.2"
    def export(self):
        copy(self, "*.txt", src=os.path.join(self.recipe_folder, ".."),
             dst=self.export_folder)
"""
        for conanfile in (base, base.replace("../*.txt", "../sibling*")):
            client = TestClient()
            client.save({"recipe/conanfile.py": conanfile,
                         "sibling/file.txt": "Hello World!"})
            client.current_folder = os.path.join(client.current_folder, "recipe")
            client.run("export . --user=lasote --channel=stable")
            layout = client.exported_layout()
            export_path = layout.export()
            content = load(os.path.join(export_path, "sibling/file.txt"))
            assert "Hello World!" == content

    def test_code_sibling(self):
        # if provided a path with slash, it will use as a export base
        client = TestClient()
        conanfile = """
import os
from conan import ConanFile
from conan.tools.files import copy
class TestConan(ConanFile):
    name = "hello"
    version = "1.2"
    def export(self):
        copy(self, "*.txt", src=os.path.join(self.recipe_folder, "..", "sibling"),
             dst=self.export_folder)
"""
        files = {"recipe/conanfile.py": conanfile,
                 "sibling/file.txt": "Hello World!"}
        client.save(files)
        client.current_folder = os.path.join(client.current_folder, "recipe")
        client.run("export . --user=lasote --channel=stable")
        layout = client.exported_layout()
        export_path = layout.export()
        content = load(os.path.join(export_path, "file.txt"))
        assert "Hello World!" == content

    def test_code_several_sibling(self):
        # if provided a path with slash, it will use as a export base
        client = TestClient()
        conanfile = textwrap.dedent("""
            import os
            from conan import ConanFile
            from conan.tools.files import copy
            class TestConan(ConanFile):
                name = "hello"
                version = "1.2"
                # exports_sources = "../test/src/*", "../cpp/*", "../include/*"
                def export_sources(self):
                    copy(self, "*", src=os.path.join(self.recipe_folder, "..", "test", "src"),
                         dst=self.export_sources_folder)
                    copy(self, "*", src=os.path.join(self.recipe_folder, "..", "cpp"),
                         dst=self.export_sources_folder)
                    copy(self, "*", src=os.path.join(self.recipe_folder, "..", "include"),
                         dst=self.export_sources_folder)

            """)
        client.save({"recipe/conanfile.py": conanfile,
                     "test/src/file.txt": "Hello World!",
                     "cpp/file.cpp": "Hello World!",
                     "include/file.h": "Hello World!"})
        client.current_folder = os.path.join(client.current_folder, "recipe")
        client.run("export . --user=lasote --channel=stable")
        layout = client.exported_layout()
        export_path = layout.export_sources()
        assert sorted(['file.txt', 'file.cpp', 'file.h']) == sorted(os.listdir(export_path))

    @pytest.mark.parametrize("filename", ["myconanfile.py", "Conanfile.py"])
    def test_filename(self, filename):
        client = TestClient()
        client.save({filename: GenConanfile("hello", "1.2")})
        client.run("export %s --user=user --channel=stable" % filename)
        assert "Exported: hello/1.2@user/stable" in client.out
        layout = client.exported_layout()
        export_path = layout.export()
        conanfile = load(os.path.join(export_path, "conanfile.py"))
        assert "name = 'hello'" in conanfile
        manifest = load(os.path.join(export_path, "conanmanifest.txt"))
        assert 'conanfile.py: 5dc49e518e15f3889cb2e097ce4d1dff' in manifest

    def test_exclude_basic(self):
        client = TestClient()
        conanfile = """
from conan import ConanFile
class TestConan(ConanFile):
    name = "hello"
    version = "1.2"
    exports = "*.txt", "!*file1.txt"
    exports_sources = "*.cpp", "!*temp.cpp"
"""

        client.save({CONANFILE: conanfile,
                     "file.txt": "",
                     "file1.txt": "",
                     "file.cpp": "",
                     "file_temp.cpp": ""})
        client.run("export .")
        layout = client.exported_layout()
        export_path = layout.export()
        exports_sources_path = layout.export_sources()
        assert os.path.exists(os.path.join(export_path, "file.txt"))
        assert not os.path.exists(os.path.join(export_path, "file1.txt"))
        assert os.path.exists(os.path.join(exports_sources_path, "file.cpp"))
        assert not os.path.exists(os.path.join(exports_sources_path, "file_temp.cpp"))

    def test_exclude_folders(self):
        client = TestClient()
        client.save({CONANFILE: GenConanfile("hello", "1.2").with_exports("*.txt", "!*/temp/*"),
                     "file.txt": "",
                     "any/temp/file1.txt": "",
                     "other/sub/file2.txt": ""})
        client.run("export .")
        layout = client.exported_layout()
        export_path = layout.export()
        assert os.path.exists(os.path.join(export_path, "file.txt"))
        assert not os.path.exists(os.path.join(export_path, "any/temp/file1.txt"))
        assert os.path.exists(os.path.join(export_path, "other/sub/file2.txt"))


class TestExport:

    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = TestClient()
        self.files = {"conanfile.py": GenConanfile("hello0", "0.1").with_exports("*"),
                      "main.cpp": "MyMain",
                      "CMakeLists.txt": "MyCmake",
                      "executable": "myexe"}
        self.ref = RecipeReference("hello0", "0.1", "lasote", "stable")
        self.client.save(self.files)
        self.client.run("export . --user=lasote --channel=stable")

    def test_basic(self):
        reg_path = self.client.exported_layout().export()
        manif = FileTreeManifest.load(reg_path)

        assert 'Exported: %s' % str(self.ref) in self.client.out
        assert 'Exported to cache folder: %s' % reg_path in self.client.out
        assert os.path.exists(reg_path)

        for name in list(self.files.keys()):
            assert os.path.exists(os.path.join(reg_path, name))

        expected_sums = {'CMakeLists.txt': '3cf710785270c7e98a30d4a90ea66492',
                         'conanfile.py': '5dbbe4328efa3342baba2a7ca961ede1',
                         'executable': 'db299d5f0d82f113fad627a21f175e59',
                         'main.cpp': 'd9c03c934a4b3b1670775c17c26f39e9'}
        assert expected_sums == manif.file_sums

    def test_case_sensitive(self):
        self.ref = RecipeReference("hello0", "0.1", "lasote", "stable")
        self.client.save({"conanfile.py": GenConanfile("hello0", "0.1").with_exports("*")})
        self.client.run("export . --user=lasote --channel=stable")
        assert "Exported: hello0/0.1@lasote/stable" in self.client.out

    def test_export_filter(self):
        self.client.save({CONANFILE: GenConanfile("openssl", "2.0.1")})
        self.client.run("export . --user=lasote --channel=stable")
        layout = self.client.exported_layout()
        export_path = layout.export()
        assert sorted(os.listdir(export_path)) == [CONANFILE, CONAN_MANIFEST]

        content = """
from conan import ConanFile

class OpenSSLConan(ConanFile):
    name = "openssl"
    version = "2.0.1"
    exports = ('*.txt', '*.h')
"""
        self.client.save({CONANFILE: content})
        self.client.run("export . --user=lasote --channel=stable")
        layout = self.client.exported_layout()
        export_path = layout.export()
        assert sorted(os.listdir(export_path)) == ['CMakeLists.txt', CONANFILE, CONAN_MANIFEST]

        # Now exports being a list instead a tuple
        content = """
from conan import ConanFile

class OpenSSLConan(ConanFile):
    name = "openssl"
    version = "2.0.1"
    exports = ['*.txt', '*.h']
"""
        self.client.save({CONANFILE: content})
        self.client.run("export . --user=lasote --channel=stable")
        layout = self.client.exported_layout()
        export_path = layout.export()
        assert sorted(os.listdir(export_path)) == ['CMakeLists.txt', CONANFILE, CONAN_MANIFEST]


class TestExportMetadata:

    def test_revision_mode_hash(self):
        t = TestClient()
        t.save({'conanfile.py': GenConanfile().with_revision_mode("hash")})
        t.run(f"export . --name=name --version=version")
        layout = t.exported_layout()
        assert layout.reference.revision == "99c241d3d47396772cd1ac5a36307a29"

    def test_revision_mode_invalid(self):
        t = TestClient()
        t.save({'conanfile.py': GenConanfile().with_revision_mode("auto")})
        t.run("export . --name=name --version=version", assert_error=True)
        assert "ERROR: Revision mode should be one of 'hash' (default), 'scm' or 'scm_folder'" in t.out

    def test_export_no_params(self):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile("lib", "1.0")})
        client.run('export .')
        assert "Exported: lib/1.0" in client.out

    def test_export_with_name_and_version(self):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile()})

        client.run('export . --name=lib --version=1.0')
        assert "Exported: lib/1.0" in client.out

    def test_export_with_only_user_channel(self):
        """This should be the recommended way and only from Conan 2.0"""
        client = TestClient()
        client.save({"conanfile.py": GenConanfile("lib", "1.0")})

        client.run('export .  --version= --user=user --channel=channel')
        assert "Exported: lib/1.0@user/channel" in client.out

    def test_export_conflict_no_user_channel(self):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile()})

        client.run('export . --name=pkg --version=0.1 --user=user --channel=channel')
        assert "Exported: pkg/0.1@user/channel" in client.out
        client.run('export . --name=pkg --version=0.1 --user=other --channel=stable')
        assert "Exported: pkg/0.1@other/stable" in client.out
        client.run('export . --name=pkg --version=0.1')
        assert "Exported: pkg/0.1" in client.out
        client.run('export . --name=pkg --version=0.1')
        assert "Exported: pkg/0.1" in client.out


@pytest.mark.skipif(platform.system() != "Linux", reason="Needs case-sensitive filesystem")
def test_export_casing():
    # https://github.com/conan-io/conan/issues/8583
    client = TestClient()
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        class Pkg(ConanFile):
            exports = "file1", "FILE1"
            exports_sources = "test", "TEST"
        """)
    client.save({"conanfile.py": conanfile,
                 "test": "some lowercase",
                 "TEST": "some UPPERCASE",
                 "file1": "file1 lowercase",
                 "FILE1": "file1 UPPERCASE"
                 })
    assert client.load("test") == "some lowercase"
    assert client.load("TEST") == "some UPPERCASE"
    assert client.load("file1") == "file1 lowercase"
    assert client.load("FILE1") == "file1 UPPERCASE"
    client.run("export . --name=pkg --version=0.1")
    layout = client.exported_layout()
    export_src_folder = layout.export_sources()
    assert load(os.path.join(export_src_folder, "test")) == "some lowercase"
    assert load(os.path.join(export_src_folder, "TEST")) == "some UPPERCASE"
    exports_folder = layout.export()
    assert load(os.path.join(exports_folder, "file1")) == "file1 lowercase"
    assert load(os.path.join(exports_folder, "FILE1")) == "file1 UPPERCASE"


def test_export_invalid_refs():
    c = TestClient()
    c.save({"conanfile.py": GenConanfile()})
    c.run("export . --name=pkg% --version=0.1", assert_error=True)
    assert "ERROR: Invalid package name 'pkg%'" in c.out
    c.run("export . --name=pkg --version=0.1%", assert_error=True)
    assert "ERROR: Invalid package version '0.1%'" in c.out
    c.run("export . --name=pkg --version=0.1 --user=user%", assert_error=True)
    assert "ERROR: Invalid package user 'user%'" in c.out
    c.run("export . --name=pkg --version=0.1 --user=user --channel=channel%", assert_error=True)
    assert "ERROR: Invalid package channel 'channel%'" in c.out


def test_allow_temp_uppercase():
    c = TestClient()
    c.save({"conanfile.py": GenConanfile()})
    c.run("export . --name=Pkg --version=0.1", assert_error=True)
    assert "ERROR: Conan packages names 'Pkg/0.1' must be all lowercase" in c.out
    assert "core:allow_uppercase_pkg_names" not in c.out
    c.save_home({"global.conf": "core:allow_uppercase_pkg_names=True"})
    c.run("export . --name=Pkg --version=0.1")
    assert "WARN: Package name 'Pkg/0.1' has uppercase, " \
           "and has been allowed by temporary config." in c.out
    assert "WARN: deprecated: The 'core:allow_uppercase_pkg_names' configuration is " \
           "deprecated" in c.out


def test_warn_special_chars_refs():
    c = TestClient()
    c.save({"conanfile.py": GenConanfile()})
    c.run("export . --name=pkg.name --version=0.1")
    assert "WARN: Name containing special chars is discouraged 'pkg.name'" in c.out
    c.run("export . --name=name --version=0.1 --user=user+some")
    assert "WARN: User containing special chars is discouraged 'user+some'" in c.out
    c.run("export . --name=pkg.name --version=0.1 --user=user --channel=channel+some")
    assert "WARN: Channel containing special chars is discouraged 'channel+some'" in c.out


def test_export_json():
    c = TestClient()
    c.save({"conanfile.py": GenConanfile()})
    c.run("export . --name=foo --version=0.1 --format json")
    info = json.loads(c.stdout)
    assert info["reference"] == "foo/0.1#4d670581ccb765839f2239cc8dff8fbd"
    assert len(info) == 1  # Only "reference" key yet
