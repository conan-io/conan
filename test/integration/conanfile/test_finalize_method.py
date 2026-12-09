import json
import os
import platform
from pathlib import Path
import textwrap

import pytest

from conan.test.assets.genconanfile import GenConanfile

from conan.test.utils.tools import TestClient
from conan.internal.util.files import load, save, rmdir, is_dirty, set_dirty

conanfile_dep = textwrap.dedent("""
    import os
    from conan import ConanFile
    from conan.tools.files import save, copy

    class TestConan(ConanFile):
        name = "dep"
        version = "1.0"
        def package(self):
            save(self, os.path.join(self.package_folder, "file.txt"), "Hello World!")
            save(self, os.path.join(self.package_folder, "file2.txt"), "Hello World 2!")

        def finalize(self):
            self.output.info(f"Running finalize method in {self.package_folder}")
            copy(self, "file.txt", src=self.immutable_package_folder, dst=self.package_folder)
            save(self, os.path.join(self.package_folder, "finalized.txt"), "finalized file")

        def package_info(self):
            self.output.info(f"Running package_info method in {self.package_folder}")
    """)


class TestBasicLocalFlows:

    @pytest.fixture
    def client(self):
        tc = TestClient()
        tc.save({"dep/conanfile.py": conanfile_dep})
        tc.run("export dep")
        return tc

    def test_basic_finalize_method(self, client):
        client.run("create dep")
        layout = client.created_layout()
        assert layout.package().endswith("p")
        assert f"Package folder {layout.package()}" in client.out
        assert f"Running finalize method in {layout.finalize()}" in client.out
        assert f"Running package_info method in {layout.finalize()}" in client.out
        client.run("install --requires=dep/1.0")
        assert f"Running package_info method in {layout.finalize()}" in client.out
        # Only issue is that the PackageLayout has no idea about the redirected package folder
        # So we have to know to check for it in tests, but oh well
        assert "finalized.txt" in os.listdir(layout.finalize())
        assert "finalized.txt" not in os.listdir(layout.package())

    def test_dependency_finalize_method(self, client):
        client.save({"app/conanfile.py": textwrap.dedent("""
                 from conan import ConanFile
                 class TestConan(ConanFile):
                     name = "app"
                     version = "1.0"
                     requires = "dep/1.0"
                     def generate(self):
                         self.output.info("Running generate method")
                         dep_pkg_folder = self.dependencies["dep"].package_folder
                         self.output.info(f"Dep package folder: {dep_pkg_folder}")
                 """)})
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run("create app")
        assert f"Dep package folder: {dep_layout.package()}" not in client.out
        assert f"Dep package folder: {dep_layout.finalize()}" in client.out

    def test_no_non_info_access(self):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile("dep", "1.0")
                     .with_finalize("self.output.info('settings.os: ' + self.settings.os)")})
        client.run("create .", assert_error=True)
        assert "'self.settings' access in 'finalize()' method is forbidden" in client.out

    def test_finalize_does_not_use_cwd_env(self):
        """ finalize() of an already built package must not pick up a conanbuild.sh/bat
        that happens to be in the user's current folder, nor write relative paths there
        """
        tc = TestClient()
        tc.save({"conanfile.py": textwrap.dedent("""
            import platform
            from conan import ConanFile
            from conan.tools.env import Environment
            from conan.tools.files import save

            class Pkg(ConanFile):
                name = "pkg"
                version = "1.0"

                def finalize(self):
                    env = Environment()
                    env.define("MY_VAR", "from_recipe")
                    with env.vars(self).apply():
                        if platform.system() == "Windows":
                            self.run("echo MY_VAR=%MY_VAR%")
                        else:
                            self.run("echo MY_VAR=$MY_VAR")
                    save(self, "finalized.txt", "relative")
            """)})
        tc.run("create .")
        assert "MY_VAR=from_recipe" in tc.out
        layout = tc.created_layout()
        assert os.path.isfile(os.path.join(layout.finalize(), "finalized.txt"))

        # Force the next install to run finalize() again, from a folder that has an unrelated
        # project build environment in it
        rmdir(layout.finalize())
        if platform.system() == "Windows":
            tc.save({"conanbuild.bat": "@echo off\nset \"MY_VAR=from_cwd\"\n"}, clean_first=True)
        else:
            tc.save({"conanbuild.sh": "export MY_VAR=from_cwd\n"}, clean_first=True)
        tc.run("install --requires=pkg/1.0 -vvv")
        assert "pkg/1.0: Calling finalize()" in tc.out
        assert "MY_VAR=from_recipe" in tc.out
        assert "MY_VAR=from_cwd" not in tc.out
        full_commands = [line for line in tc.out.splitlines() if "Full command:" in line]
        assert full_commands and not any("conanbuild" in line for line in full_commands)
        assert os.path.isfile(os.path.join(layout.finalize(), "finalized.txt"))
        assert not os.path.exists(os.path.join(tc.current_folder, "finalized.txt"))

    @pytest.fixture
    def failing_client(self):
        tc = TestClient()
        tc.save({"conanfile.py": textwrap.dedent("""
            import os
            from conan import ConanFile
            from conan.tools.files import save

            class Pkg(ConanFile):
                name = "pkg"
                version = "1.0"

                def finalize(self):
                    save(self, os.path.join(self.package_folder, "partial.txt"), "")
                    if self.conf.get("user.test:fail_finalize", check_type=bool):
                        raise Exception("Finalize failed!")
                    save(self, os.path.join(self.package_folder, "finalized.txt"), "")
            """)})
        tc.run("create .")
        return tc

    def test_failed_finalize_is_retried(self, failing_client):
        """ A finalize() that raised must not leave a finalize folder that later installs use
        as if it was complete. It is kept for inspection until the next install runs finalize()
        again
        """
        tc = failing_client
        layout = tc.created_layout()
        finalize_folder = layout.finalize()
        rmdir(finalize_folder)

        tc.run("install --requires=pkg/1.0 -c user.test:fail_finalize=True", assert_error=True)
        assert "Finalize failed!" in tc.out
        assert is_dirty(finalize_folder)
        assert os.listdir(finalize_folder) == ["partial.txt"]
        tc.run(f"cache path {layout.reference}")
        assert tc.stdout.strip() == finalize_folder
        assert "finalize() failed or was interrupted, its folder can be incomplete" in tc.stderr

        tc.run("install --requires=pkg/1.0")
        assert ("Removed dirty finalize folder of a failed or interrupted finalize(): "
                f"{finalize_folder}") in tc.out
        assert "pkg/1.0: Calling finalize()" in tc.out
        assert not is_dirty(finalize_folder)
        assert os.path.isfile(os.path.join(finalize_folder, "finalized.txt"))
        tc.run(f"cache path {layout.reference}")
        assert tc.stdout.strip() == finalize_folder
        assert "finalize() failed" not in tc.stderr

    def test_interrupted_finalize_is_retried(self, failing_client):
        """ Same if the process was killed while running finalize(), so no exception handling
        could run: the folder is left dirty and the next install removes it
        """
        tc = failing_client
        layout = tc.created_layout()
        finalize_folder = layout.finalize()
        os.remove(os.path.join(finalize_folder, "finalized.txt"))
        set_dirty(finalize_folder)

        tc.run(f"cache path {layout.reference}")
        assert tc.stdout.strip() == finalize_folder
        assert "finalize() failed or was interrupted, its folder can be incomplete" in tc.stderr
        tc.run("install --requires=pkg/1.0")
        assert ("Removed dirty finalize folder of a failed or interrupted finalize(): "
                f"{finalize_folder}") in tc.out
        assert "pkg/1.0: Calling finalize()" in tc.out
        assert not is_dirty(finalize_folder)
        assert os.path.isfile(os.path.join(finalize_folder, "finalized.txt"))

    def test_dirty_finalize_cache_path_risk(self, failing_client):
        """ The cache path warning for a dirty finalize folder is a "risk" one, so users can make
        it fail, and its error still shows the folder to inspect
        """
        tc = failing_client
        layout = tc.created_layout()
        set_dirty(layout.finalize())
        tc.save_home({"global.conf": "core:warnings_as_errors=['risk']"})
        tc.run(f"cache path {layout.reference}", assert_error=True)
        assert "finalize() failed or was interrupted, its folder can be incomplete: " \
               f"{layout.finalize()}" in tc.out

    def test_failed_finalize_warnings_as_errors(self, failing_client):
        """ core:warnings_as_errors must not hide the finalize() error, nor make the next install
        fail when it removes the dirty finalize folder
        """
        tc = failing_client
        layout = tc.created_layout()
        rmdir(layout.finalize())
        tc.save_home({"global.conf": "core:warnings_as_errors=['*']"})

        tc.run("install --requires=pkg/1.0 -c user.test:fail_finalize=True", assert_error=True)
        assert "Finalize failed!" in tc.out
        tc.run("install --requires=pkg/1.0")
        assert "Removed dirty finalize folder of a failed or interrupted finalize()" in tc.out
        assert "pkg/1.0: Calling finalize()" in tc.out
        assert not is_dirty(layout.finalize())
        assert os.path.isfile(os.path.join(layout.finalize(), "finalized.txt"))

    def test_finalize_moves_from_package(self):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile("dep", "1.0")
                     .with_import("from conan.tools.files import save, rename",
                                  "import os")
                     .with_option("move", [True, False])
                     .with_package('save(self, os.path.join(self.package_folder, "file.txt"), "Hello World!")',
                                   "save(self, os.path.join(self.package_folder, 'file2.txt'), 'Hello World 2!')")
                     # This is NOT allowed, moving from package to finalize is forbidden, only as test to ensure consistency
                     .with_finalize("rename(self, os.path.join(self.immutable_package_folder, 'file.txt'), os.path.join(self.package_folder, 'file.txt')) if self.info.options.move else None")})
        client.run("create . -o=dep/*:move=True")
        dep_moved_layout = client.created_layout()
        assert "file.txt" in os.listdir(dep_moved_layout.finalize())
        assert "file.txt" not in os.listdir(dep_moved_layout.package())

        client.run("create . -o=dep/*:move=False")
        dep_kept_layout = client.created_layout()
        assert "file.txt" not in os.listdir(dep_kept_layout.finalize())
        assert "file.txt" in os.listdir(dep_kept_layout.package())

        # Now we can check that the package_id is the same for both
        assert dep_moved_layout.reference.package_id != dep_kept_layout.reference.package_id

        # This now breaks if we try to cache check-integrity the moved package
        client.run(f"cache check-integrity {dep_moved_layout.reference}", assert_error=True)
        assert "There are corrupted artifacts" in client.out

        client.run(f"cache check-integrity {dep_kept_layout.reference}")
        assert "There are corrupted artifacts" not in client.out

    def test_cache_path_command(self, client):
        client.run("create dep")
        dep_layout = client.created_layout()
        pref = client.created_package_reference("dep/1.0")
        client.run(f"cache path {pref}")
        assert dep_layout.package() not in client.out
        assert dep_layout.finalize() in client.out

    def test_remove_deletes_correct_folders(self, client):
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run("remove * -c")
        assert not os.path.exists(dep_layout.package())
        assert not os.path.exists(dep_layout.finalize())

    def test_save_restore_cache(self, client):
        # Not created in the cache, just exported, nothing breaks because there is not even a package there
        client.run("cache save *:*")
        # Check pkglist.json has not been created inside conan cache folder
        assert not any(Path(client.cache_folder).rglob("pgklist.json"))
        client.run("remove * -c")
        client.run("cache restore conan_cache_save.tgz")
        # Check the extracted pkglist does not persist in the cache after restore
        assert not any(Path(client.cache_folder).rglob("pgklist.json"))

        # Now create the package and then save/restore
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run("cache save *:* -f=json", redirect_stdout="saved.json")
        saved = json.loads(client.load("saved.json"))
        pref = dep_layout.reference
        saved_pkg_folder = saved["Local Cache"]["dep/1.0"]["revisions"][pref.ref.revision]["packages"][pref.package_id]["revisions"][pref.revision]["package_folder"]
        assert saved_pkg_folder in dep_layout.package().replace("\\", "/")
        client.run("remove * -c")
        assert not os.path.exists(dep_layout.package())
        assert not os.path.exists(dep_layout.finalize())
        client.run("cache restore conan_cache_save.tgz")
        client.run(f"cache path {dep_layout.reference}")
        package_folder = client.out.strip()

        # The finalize() folder does not exist as restoring is not considered usage, so it never runs
        # so this is just the immutable package_folder
        assert "finalized.txt" not in os.listdir(package_folder)

        # But as soon as you call conan finalize, finalize() is called and so it's used,
        # so package_folder will be the finalize folder
        client.run("install --requires=dep/1.0")
        client.run(f"cache path {dep_layout.reference}")
        package_folder = client.out.strip()
        assert "finalized.txt" in os.listdir(package_folder)

    def test_graph_info_output(self, client):
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run("install --requires=dep/1.0 -f=json", redirect_stdout="finalize.json")
        finalize_output = json.loads(client.load("finalize.json"))
        assert finalize_output["graph"]["nodes"]["1"]["package_folder"] == dep_layout.finalize()
        assert finalize_output["graph"]["nodes"]["1"]["immutable_package_folder"] == dep_layout.package()

    def test_create_pkglist_output(self, client):
        client.run("create dep -f=json", redirect_stdout="created.json")
        created_pkgid = client.created_package_id("dep/1.0")
        client.run("list --graph=created.json --graph-binaries=build")
        assert created_pkgid in client.out

    def test_vendorized_basic(self, client):
        client.run("create dep")
        client.save({"vendor/conanfile.py": GenConanfile("vendor", "1.0")
                     .with_import("from conan.tools.files import copy")
                     .with_class_attribute("vendor=True")
                     .with_requires("dep/1.0")
                     .with_package("copy(self, 'file.txt', src=self.dependencies['dep'].package_folder, dst=self.package_folder)",
                                   "copy(self, 'finalized.txt', src=self.dependencies['dep'].package_folder, dst=self.package_folder)",
                                   "copy(self, 'file2.txt', src=self.dependencies['dep'].immutable_package_folder, dst=self.package_folder)")})
        client.run("create vendor")
        vendor_layout = client.created_layout()
        assert "file.txt" in os.listdir(vendor_layout.package())
        assert "finalized.txt" in os.listdir(vendor_layout.package())
        assert "file2.txt" in os.listdir(vendor_layout.package())

    def test_check_integrity(self, client):
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run(f"cache check-integrity {dep_layout.reference}")
        assert "There are corrupted artifacts" not in client.out
        # Even if we re-change the finalize folder contents, it should still be fine
        save(os.path.join(dep_layout.finalize(), "finalized.txt"), "Modified!")
        client.run(f"cache check-integrity {dep_layout.reference}")
        assert "There are corrupted artifacts" not in client.out
        # But as soon as we change the package, it should still fail like a normal package would
        save(os.path.join(dep_layout.package(), "file.txt"), "Modified!")
        client.run(f"cache check-integrity {dep_layout.reference}", assert_error=True)
        assert "There are corrupted artifacts" in client.out

    @pytest.mark.parametrize("with_finalize_method", [True, False])
    def test_access_immutable_from_consumer(self, client, with_finalize_method):
        if not with_finalize_method:
            client.save({"dep/conanfile.py": GenConanfile("dep", "1.0")})
        client.save({"app/conanfile.py": GenConanfile("app", "1.0")
                     .with_requires("dep/1.0")
                     .with_package("dep = self.dependencies['dep/1.0']",
                                   "self.output.info(f'Immutable package: {dep.immutable_package_folder}')",
                                   # TODO: Think about if we want this interface
                                   # "self.output.info(f'finalize: {dep.finalize_folder}')",
                                   "self.output.info(f'Package: {dep.package_folder}')")})
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run("create app")
        assert f"Immutable package: {dep_layout.package()}" in client.out
        # assert f"app/1.0: finalize: {dep_layout.finalize()}" in client.out
        if with_finalize_method:
            assert f"Package: {dep_layout.finalize()}" in client.out
        else:
            assert f"Package: {dep_layout.package()}" in client.out

    def test_cache_modification_of_custom_conf_based_on_settings(self):
        tc = TestClient()
        tc.save({"conanfile.py": GenConanfile("dep", "1.0")
                .with_import("from conan.tools.files import save",
                             "import os")
                .with_option("myoption", [True, False])
                .with_option("otheroption", [True, False])
                .with_default_option("myoption", False)
                .with_default_option("otheroption", False)
                .with_setting("os")
                .with_package_id("del self.info.options.myoption")
                .with_finalize("save(self, os.path.join(self.package_folder, 'file.txt'), 'Hello World!')",
                              "save(self, os.path.join(self.package_folder, 'os.conf'), str(self.info.settings.os))",
                              "save(self, os.path.join(self.package_folder, 'option.conf'), str(self.info.options.get_safe('myoption')))",
                              "save(self, os.path.join(self.package_folder, 'otheroption.conf'), str(self.info.options.otheroption))")})
        tc.run("create . -s=os=Linux -o=&:myoption=True -o=&:otheroption=True")
        layout = tc.created_layout()
        assert "file.txt" in os.listdir(layout.finalize())
        assert tc.load(os.path.join(layout.finalize(), "os.conf")) == "Linux"
        # This is problematic, it means that the mapping for finalize() and package_id would not be 1:1 and could be outdated
        assert tc.load(os.path.join(layout.finalize(), "option.conf")) == "None"
        assert tc.load(os.path.join(layout.finalize(), "otheroption.conf")) == "True"


class TestToolRequiresFlows:
    def test_tool_requires(self):
        tc = TestClient()
        tc.save({"dep/conanfile.py": textwrap.dedent("""
            import os
            from conan import ConanFile
            from conan.tools.files import save, copy

            class TestConan(ConanFile):
                name = "dep"
                version = "1.0"
                package_type = "application"
                def package(self):
                    save(self, os.path.join(self.package_folder, "bin", "executable.txt"), "Base")

                def finalize(self):
                    self.output.info(f"Running finalize method in {self.package_folder}")
                    copy(self, "*", src=self.immutable_package_folder, dst=self.package_folder)
                    save(self, os.path.join(self.package_folder, "bin", "finalized.txt"), "finalized file")

                def package_info(self):
                    self.output.info(f"Running package_info method in {self.package_folder}")
                    self.cpp_info.bindirs = ["bin"]

            """), "app/conanfile.py": textwrap.dedent("""
            from conan import ConanFile
            import os

            class TestConan(ConanFile):
                name = "app"
                version = "1.0"

                def build_requirements(self):
                    self.tool_requires("dep/1.0")

                def build(self):
                    self.output.info("Running build method")
                    bindir = self.dependencies.build['dep'].cpp_info.bindir
                    self.output.info(f"Dep bindir: {bindir}")
                    self.output.info(f"Is finalized? {os.path.exists(os.path.join(bindir, 'finalized.txt'))}")
            """)})
        tc.run("create dep --build-require")
        dep_layout = tc.created_layout()
        tc.run("create app")
        # This fails. cpp_info is using the original package folder to construct the final path
        assert f"Dep bindir: {dep_layout.finalize()}" in tc.out
        assert "Is finalized? True" in tc.out

    def test_test_package_uses_created_tool_which_modifies_pkgfolder(self):
        tc = TestClient()
        tc.save({"conanfile.py": GenConanfile("app", "1.0")
                .with_import("from conan.tools.files import save")
                .with_package_type("application")
                .with_package("save(self, 'file.txt', 'Hello World!')")
                .with_package_info({"bindirs": ["bin"]})
                .with_finalize("save(self, 'finalized.txt', 'finalized file')"),
                 "test_package/conanfile.py": GenConanfile()
                .with_import("from conan.tools.files import save",
                             "import os")
                .with_test_reference_as_build_require()
                .with_test("bindir = self.dependencies.build[self.tested_reference_str].cpp_info.bindir",
                           "self.output.info(f'Bindir: {bindir}')",
                           "save(self, os.path.join(bindir, '__pycache__.pyc'), 'Test file')")})
        tc.run("create . --build-require")
        app_layout = tc.created_layout()
        assert f"Bindir: {os.path.join(app_layout.finalize(), 'bin')}" in tc.out
        tc.run(f"cache check-integrity {app_layout.reference}")
        assert "There are corrupted artifacts" not in tc.out

    def test_multiple_instances_of_finalized_package(self):
        tc = TestClient()
        tc.save({"tool/conanfile.py": GenConanfile("tool", "1.0")
                    .with_package_type("application")
                    .with_finalize("self.output.info('RUNNING MY FINALIZE')"),
                "liba/conanfile.py": GenConanfile("liba", "1.0").with_tool_requires("tool/1.0"),
                "libb/conanfile.py": GenConanfile("libb", "1.0").with_tool_requires("tool/1.0"),
                "consumer/conanfile.py": GenConanfile("consummer", "1.0")
                    .with_requires("liba/1.0")
                    .with_requires("libb/1.0")})

        tc.run("export tool")
        tc.run("export liba")
        tc.run("export libb")
        tc.run("install consumer -c:a tools.graph:skip_binaries=False -b missing")

        # The finalize() method of the tool should only be called once, even if multiple packages depend on it
        assert tc.out.count("RUNNING MY FINALIZE") == 1
        # Finalize folder conan output should be printed only once
        assert tc.out.count("Finalized folder ") == 1


class TestRemoteFlows:

    @pytest.fixture
    def client(self):
        tc = TestClient(default_server_user=True)
        tc.save({"dep/conanfile.py": conanfile_dep})
        tc.run("export dep")
        return tc

    def test_remote_upload_finalize_method(self, client):
        client.run("create dep")
        created_pref = client.created_package_reference("dep/1.0")
        client.run("upload * -r=default -c")

        # Only the package folder is uploaded, not the finalize folder
        uploaded_pref_path = client.servers["default"].test_server.server_store.package(created_pref)
        manifest_contents = load(os.path.join(uploaded_pref_path, "conanmanifest.txt"))
        assert "file.txt" in manifest_contents
        assert "finalized.txt" not in manifest_contents

        client.run("remove * -c")
        client.run(f"download {created_pref} -r=default")
        downloaded_pref_layout = client.get_latest_pkg_layout(created_pref)
        assert "file.txt" in os.listdir(downloaded_pref_layout.package())
        # Download is not an "usage" of the package, so no finalize() is yet executed
        assert "finalized.txt" not in os.listdir(downloaded_pref_layout.package())
        assert not os.path.exists(os.path.join(downloaded_pref_layout.finalize()))

        client.run(f"cache path {created_pref}")
        package_folder = client.out.strip()
        assert package_folder == downloaded_pref_layout.package()
        assert package_folder.endswith("p")
        # Now this finalize will run the finalize() method
        client.run("install --requires=dep/1.0")
        assert f"Running finalize method in {downloaded_pref_layout.finalize()}" in client.out

        client.run("remove * -c")
        client.run("install --requires=dep/1.0 -r=default")
        assert "dep/1.0: Calling finalize()" in client.out
        assert f"Running finalize method in {downloaded_pref_layout.finalize()}" in client.out

    def test_upload_verify_integrity(self, client):
        client.run("create dep")
        dep_layout = client.created_layout()
        client.run("upload * -r=default -c --check")
        assert f"dep/1.0#{dep_layout.reference.ref.revision}:{dep_layout.reference.package_id}" \
               f"#{dep_layout.reference.revision}: Integrity check: ok" in client.out
        assert "There are corrupted artifacts" not in client.out
