import json
import os
import shutil
import textwrap

import pytest

from conan.api.model import RecipeReference
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.mocks import ConanFileMock
from conan.test.utils.scm import create_local_git_repo
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import TestClient
from conan.internal.util.files import save_files
from conan.tools.files import replace_in_file


class TestWorkspaceRoot:

    def test_workspace_root(self):
        c = TestClient()
        # Just check the root command works
        c.run("workspace root", assert_error=True)
        assert "ERROR: Workspace not defined, please create" in c.out

        # error, conanws/ folder does not contain conanws.[py | yml]
        c.save({"conanws/test.txt": ""})
        with c.chdir("conanws"):
            c.run("workspace root", assert_error=True)
            assert "ERROR: Workspace not defined, please create" in c.out
            c.save({"conanws.yml": ""})
            c.run("workspace root")
            assert c.current_folder in c.stdout

        # error, empty .py
        c.save({"conanws.py": ""}, clean_first=True)
        c.run("workspace root", assert_error=True)
        assert "Error loading conanws.py" in c.out
        assert "No subclass of Workspace" in c.out

        c.save({"conanws.yml": ""}, clean_first=True)
        c.run("workspace root")
        assert c.current_folder in c.stdout


class TestAddRemove:

    def test_add(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "dep1/conanfile.py": GenConanfile("dep1", "0.1"),
                "dep2/conanfile.py": GenConanfile("dep2", "0.1"),
                "dep3/conanfile.py": GenConanfile("dep3", "0.1")})
        c.run("workspace add dep1")
        assert "Reference 'dep1/0.1' added to workspace" in c.out
        c.run("workspace info")
        assert "dep1/0.1" in c.out
        assert "dep2" not in c.out
        c.run("editable list")  # No editables in global
        assert "dep1" not in c.out
        assert "dep2" not in c.out
        c.run("workspace add dep2")
        assert "Reference 'dep2/0.1' added to workspace" in c.out
        c.run("workspace info")
        assert "dep1/0.1" in c.out
        assert "dep2/0.1" in c.out

        with c.chdir(temp_folder()):  # If we move to another folder, outside WS, no editables
            c.run("editable list")
            assert "dep1" not in c.out
            assert "dep2" not in c.out

        c.run("workspace info")
        assert "dep1/0.1" in c.out
        assert "dep2/0.1" in c.out

        c.run("workspace remove dep1")
        c.run("workspace info")
        assert "dep1/0.1" not in c.out
        assert "dep2/0.1" in c.out

        c.run("workspace remove dep2")
        c.run("workspace info")
        assert "dep1/0.1" not in c.out
        assert "dep2/0.1" not in c.out

    def test_add_from_outside(self):
        c = TestClient()
        c.save({"sub/conanws.yml": "",
                "sub/dep1/conanfile.py": GenConanfile("dep1", "0.1"),
                "sub/dep2/conanfile.py": GenConanfile("dep2", "0.1")})
        with c.chdir("sub"):
            c.run("workspace add dep1")
            assert "Reference 'dep1/0.1' added to workspace" in c.out
            c.run("workspace add dep2")
            assert "Reference 'dep2/0.1' added to workspace" in c.out
            c.run("workspace info")
            assert "dep1/0.1" in c.out
            assert "dep2/0.1" in c.out
        assert c.load_home("editable_packages.json") is None

        c.run("editable list")
        assert "dep1" not in c.out
        assert "dep2" not in c.out
        assert c.load_home("editable_packages.json") is None
        with c.chdir("sub"):
            c.run("editable add dep1")
            assert c.load_home("editable_packages.json") is not None
            c.run("editable list")
            assert "dep1/0.1" in c.out
            assert "dep2/0.1" not in c.out
            c.run("workspace info")
            assert "dep1" in c.out
            assert "dep2" in c.out

        c.run("editable list")
        assert "dep1/0.1" in c.out
        assert "dep2" not in c.out

    def test_add_modified(self):
        # https://github.com/conan-io/conan/issues/18942
        c = TestClient()
        c.save({"conanws.yml": "",
                "dep1/conanfile.py": GenConanfile("dep1", "0.1")})
        c.run("workspace add dep1")
        assert "Reference 'dep1/0.1' added to workspace" in c.out
        c.run("workspace info")
        assert "dep1/0.1" in c.out
        c.save({"dep1/conanfile.py": GenConanfile("dep1", "0.2")})
        c.run("workspace add dep1")
        assert "Package dep1 already exists, updating its reference" in c.out
        assert "Reference 'dep1/0.2' added to workspace" in c.out
        c.run("workspace info")
        assert "dep1/0.2" in c.out
        assert "dep1/0.1" not in c.out

    def test_add_output_folder_updated(self):
        # https://github.com/conan-io/conan/issues/19987
        # When re-adding a package with --output-folder, the output_folder
        # should be updated, not silently ignored.
        c = TestClient()
        c.save({"conanws.yml": "",
                "dep1/conanfile.py": GenConanfile("dep1", "0.1")})
        c.run('workspace add dep1 --output-folder myout')
        assert "Reference 'dep1/0.1' added to workspace" in c.out
        ws = c.load("conanws.yml")
        assert "output_folder: myout" in ws
        # Change version and re-add with a different output-folder
        c.save({"dep1/conanfile.py": GenConanfile("dep1", "0.2")})
        c.run('workspace add dep1 --output-folder newout')
        assert "Package dep1 already exists, updating its reference" in c.out
        assert "Reference 'dep1/0.2' added to workspace" in c.out
        ws = c.load("conanws.yml")
        assert "output_folder: newout" in ws
        # output_folder for myout should no longer be there
        assert "output_folder: myout" not in ws

    def test_add_output_folder_removed_when_omitted(self):
        # When re-adding without --output-folder, the existing output_folder
        # should be removed from the workspace entry.
        c = TestClient()
        c.save({"conanws.yml": "",
                "dep1/conanfile.py": GenConanfile("dep1", "0.1")})
        c.run("workspace add dep1 --output-folder myout")
        assert "Reference 'dep1/0.1' added to workspace" in c.out
        ws = c.load("conanws.yml")
        assert "output_folder: myout" in ws
        # Re-add without output-folder â€” should remove it
        c.save({"dep1/conanfile.py": GenConanfile("dep1", "0.2")})
        c.run("workspace add dep1")
        assert "Package dep1 already exists, updating its reference" in c.out
        assert "Reference 'dep1/0.2' added to workspace" in c.out
        ws = c.load("conanws.yml")
        assert "output_folder" not in ws

    @pytest.mark.parametrize("api", [False, True])
    def test_dynamic_editables(self, api):
        c = TestClient()
        conanfile = textwrap.dedent("""
            import os
            from conan import ConanFile
            from conan.tools.files import load
            class Lib(ConanFile):
                def set_name(self):
                    self.name = load(self, os.path.join(self.recipe_folder, "name.txt"))
                def set_version(self):
                    self.version = load(self, os.path.join(self.recipe_folder, "version.txt"))
            """)
        if not api:
            workspace = textwrap.dedent("""\
                import os
                from conan import Workspace

                class MyWorkspace(Workspace):
                    def packages(self):
                        result = []
                        for f in os.listdir(self.folder):
                            if os.path.isdir(os.path.join(self.folder, f)):
                                full_path = os.path.join(self.folder, f, "name.txt")
                                name = open(full_path).read().strip()
                                version = open(os.path.join(self.folder, f,
                                                            "version.txt")).read().strip()
                                result.append({"path": f, "ref": f"{name}/{version}"})
                        return result
                """)
        else:
            workspace = textwrap.dedent("""\
                import os
                from conan import Workspace

                class MyWorkspace(Workspace):
                    def packages(self):
                        result = []
                        for f in os.listdir(self.folder):
                            if os.path.isdir(os.path.join(self.folder, f)):
                                conanfile = self.load_conanfile(f)
                                result.append({"path": f,
                                               "ref": f"{conanfile.name}/{conanfile.version}"})
                        return result
               """)

        c.save({"conanws.py": workspace,
                "dep1/conanfile.py": conanfile,
                "dep1/name.txt": "pkg",
                "dep1/version.txt": "2.1"})
        c.run("workspace info --format=json")
        info = json.loads(c.stdout)
        assert info["packages"] == [{"ref": "pkg/2.1", "path": "dep1"}]
        c.save({"dep1/name.txt": "other",
                "dep1/version.txt": "14.5"})
        c.run("workspace info --format=json")
        info = json.loads(c.stdout)
        assert info["packages"] == [{"ref": "other/14.5", "path": "dep1"}]
        c.run("install --requires=other/14.5")
        # Doesn't fail
        assert "other/14.5 - Editable" in c.out
        with c.chdir("dep1"):
            c.run("install --requires=other/14.5")
            # Doesn't fail
            assert "other/14.5 - Editable" in c.out

    def test_api_dynamic_version_run(self):
        # https://github.com/conan-io/conan/issues/17306
        c = TestClient()
        conanfile = textwrap.dedent("""
            from io import StringIO
            from conan import ConanFile
            class Lib(ConanFile):
                name= "pkg"
                def set_version(self):
                    my_buf = StringIO()
                    self.run('echo 2.1', stdout=my_buf)
                    self.version = my_buf.getvalue().strip()
            """)

        workspace = textwrap.dedent("""\
            import os
            from conan import Workspace

            class MyWorkspace(Workspace):
                def packages(self):
                    conanfile = self.load_conanfile("dep1")
                    return [{"path": "dep1", "ref": f"{conanfile.name}/{conanfile.version}"}]
            """)

        c.save({"conanws.py": workspace,
                "dep1/conanfile.py": conanfile})
        c.run("workspace info --format=json")
        info = json.loads(c.stdout)
        assert info["packages"] == [{"ref": "pkg/2.1", "path": "dep1"}]
        c.run("install --requires=pkg/2.1")
        # it will not fail

    def test_api_dynamic_any_version(self):
        # For workspace, the version of the conanfile can be ignored if the
        # workspace define a different version.
        c = TestClient()
        workspace = textwrap.dedent("""\
            import os
            from conan import Workspace

            class MyWorkspace(Workspace):
                def packages(self):
                    return [{"path": "dep1", "ref": "pkg/1.2.3"}]
            """)

        c.save({"conanws.py": workspace,
                "dep1/conanfile.py": GenConanfile("pkg", "0.1")})
        c.run("workspace info --format=json")
        info = json.loads(c.stdout)
        assert info["packages"] == [{"ref": "pkg/1.2.3", "path": "dep1"}]
        c.run("install --requires=pkg/1.2.3")
        # it will not fail

    def test_replace_requires(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "pkga/conanfile.py": GenConanfile("pkga", "0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/develop"),
                "pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_requires("pkgb/0.1",
                                                                               "pkga/0.1"),
                "myreplaces": "[replace_requires]\npkga/develop: pkga/0.1"})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace add pkgc")
        c.run("workspace info --format=json")

        info = json.loads(c.stdout)
        assert info["packages"] == [{'path': 'pkga', 'ref': 'pkga/0.1'},
                                    {'path': 'pkgb', 'ref': 'pkgb/0.1'},
                                    {'path': 'pkgc', 'ref': 'pkgc/0.1'}]
        c.run("install --requires=pkgc/0.1", assert_error=True)
        assert "Version conflict: Conflict between pkga/develop and pkga/0.1 in the graph" in c.out
        # it will not fail
        c.run("install --requires=pkgc/0.1 -pr=default -pr=myreplaces")
        assert "pkga/0.1 - Editable" in c.out
        assert "pkga/develop: pkga/0.1" in c.out

    def test_error_uppercase(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "conanfile.py": GenConanfile("Pkg", "0.1")})
        c.run("workspace add .", assert_error=True)
        assert "ERROR: Conan packages names 'Pkg/0.1' must be all lowercase" in c.out
        c.save({"conanfile.py": GenConanfile()})
        c.run("workspace add . --name=Pkg --version=0.1", assert_error=True)
        assert "ERROR: Conan packages names 'Pkg/0.1' must be all lowercase" in c.out

    def test_error_uppercase_discovery(self):
        # https://github.com/conan-io/conan/issues/20553
        # Uppercase names defined in conanws.yml must also be rejected during workspace discovery,
        # not only by "workspace add"
        c = TestClient()
        c.save({"conanws.yml": "packages:\n  - path: pkg\n",
                "pkg/conanfile.py": GenConanfile("Pkg", "0.1")})
        c.run("workspace install", assert_error=True)
        assert "ERROR: Conan packages names 'Pkg/0.1' must be all lowercase" in c.out

        # Same if the reference is defined in the conanws.yml
        c.save({"conanws.yml": "packages:\n  - path: pkg\n    ref: Pkg/0.1\n",
                "pkg/conanfile.py": GenConanfile()})
        c.run("workspace install", assert_error=True)
        assert "ERROR: Conan packages names 'Pkg/0.1' must be all lowercase" in c.out

    def test_add_open_error(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "dep/conanfile.py": GenConanfile("dep", "0.1")})
        c.run("workspace add dep")
        c.run("workspace open dep/0.1", assert_error=True)
        assert "ERROR: Can't open a dependency that is already an editable: dep/0.1" in c.out

    def test_remove_product(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "mydeppkg/conanfile.py": GenConanfile("mydeppkg", "0.1")})
        c.run("workspace add mydeppkg")
        c.run("workspace remove mydeppkg")
        c.run("workspace info")
        assert "mydeppkg" not in c.out

    def test_remove_removed_folder(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "mydeppkg/conanfile.py": GenConanfile("mydeppkg", "0.1")})
        c.run("workspace add mydeppkg")
        # If we now remove the folder
        shutil.rmtree(os.path.join(c.current_folder, "mydeppkg"))
        # It can still be removed by path, even if the path doesn't exist
        c.run("workspace remove mydeppkg")
        assert "Removed from workspace: mydeppkg" in c.out
        c.run("workspace info")
        assert "mydeppkg" not in c.out

    def test_custom_add_remove(self):
        c = TestClient()

        workspace = textwrap.dedent("""\
            import os
            from conan import Workspace

            class MyWorkspace(Workspace):
                def name(self):
                    return "myws"

                def add(self, ref, path, *args, **kwargs):
                    self.output.info(f"Adding {ref} at {path}")
                    super().add(ref, path, *args, **kwargs)

                def remove(self, path, *args, **kwargs):
                    self.output.info(f"Removing {path}")
                    return super().remove(path, *args, **kwargs)
            """)

        c.save({"conanws.py": workspace,
                "dep/conanfile.py": GenConanfile("dep", "0.1")})
        c.run("workspace add dep")
        assert "Workspace 'myws': Adding dep/0.1" in c.out
        c.run("workspace info")
        assert "dep/0.1" in c.out
        c.run("workspace remove dep")
        assert "Workspace 'myws': Removing" in c.out
        c.run("workspace info")
        assert "dep/0.1" not in c.out

    def test_remove_non_existing_error(self):
        c = TestClient()
        c.save({"conanws.yml": ""})
        c.run("workspace remove kk", assert_error=True)
        assert "ERROR: No editable package to remove from this path: kk" in c.out


class TestOpenAdd:
    def test_without_git(self):
        t = TestClient(default_server_user=True)
        t.save({"conanfile.py": GenConanfile("pkg", "0.1")})
        t.run("create .")
        t.run("upload * -r=default -c")

        c = TestClient(servers=t.servers)
        c.run(f"workspace open pkg/0.1")
        assert "name = 'pkg'" in c.load("pkg/conanfile.py")

        # The add should work the same
        c2 = TestClient(servers=t.servers)
        c2.save({"conanws.yml": ""})
        c2.run(f"workspace add --ref=pkg/0.1")
        assert "name = 'pkg'" in c2.load("pkg/conanfile.py")
        c2.run("workspace info")
        assert "pkg/0.1" in c2.out

    def test_without_git_export_sources(self):
        t = TestClient(default_server_user=True)
        t.save({"conanfile.py": GenConanfile("pkg", "0.1").with_exports_sources("*.txt"),
                "CMakeLists.txt": "mycmake"})
        t.run("create .")
        t.run("upload * -r=default -c")

        c = TestClient(servers=t.servers)
        c.run("workspace open pkg/0.1")
        assert "name = 'pkg'" in c.load("pkg/conanfile.py")
        assert "mycmake" in c.load("pkg/CMakeLists.txt")

    def test_workspace_git_scm(self):
        folder = temp_folder()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            from conan.tools.scm import Git

            class Pkg(ConanFile):
                name = "pkg"
                version = "0.1"
                def export(self):
                    git = Git(self)
                    git.coordinates_to_conandata()
            """)
        url, commit = create_local_git_repo(files={"conanfile.py": conanfile}, folder=folder,
                                            branch="mybranch")
        t1 = TestClient(default_server_user=True)
        t1.run_command('git clone "file://{}" .'.format(url))
        t1.run("create .")
        t1.run("upload * -r=default -c")

        c = TestClient(servers=t1.servers)
        c.run("workspace open pkg/0.1")
        assert c.load("pkg/conanfile.py") == conanfile

        c2 = TestClient(servers=t1.servers)
        c2.save({"conanws.yml": ""})
        c2.run(f"workspace add --ref=pkg/0.1")
        assert 'name = "pkg"' in c2.load("pkg/conanfile.py")
        c2.run("workspace info")
        assert "pkg/0.1" in c2.out

    def test_open_missing_all_from_workspace_def(self):
        # Upload pkga and pkgb so they can be opened from remote
        t = TestClient(default_server_user=True)
        t.save({"pkga/conanfile.py": GenConanfile("pkga", "0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1")})
        t.run("create pkga")
        t.run("create pkgb")
        t.run("upload * -r=default -c")

        # Workspace defines both packages but only pkga folder exists locally
        c = TestClient(servers=t.servers)
        c.save({"conanws.yml": textwrap.dedent("""\
                    packages:
                      - path: pkga
                        ref: pkga/0.1
                      - path: pkgb
                        ref: pkgb/0.1
                    """),
                "pkga/conanfile.py": GenConanfile("pkga", "0.1")})
        c.run("workspace open")
        assert "already exists, skipping" in c.out
        assert "Opening package 'pkgb/0.1'" in c.out
        assert "name = 'pkgb'" in c.load("pkgb/conanfile.py")

        # Re-running is a no-op: both folders are present now
        c.run("workspace open")
        assert "Opening package" not in c.out

    def test_open_from_subfolder_clones_into_workspace_root(self):
        # A workspace exists and the user runs 'open'/'add --ref' from a package subfolder.
        # The clone must land in the workspace root, not inside the subfolder.
        t = TestClient(default_server_user=True)
        t.save({"conanfile.py": GenConanfile("pkg", "0.1")})
        t.run("create .")
        t.run("upload * -r=default -c")

        c = TestClient(servers=t.servers)
        c.save({"conanws.yml": "",
                "sub/placeholder.txt": ""})
        with c.chdir("sub"):
            c.run("workspace open pkg/0.1")
        assert "name = 'pkg'" in c.load("pkg/conanfile.py")
        assert not os.path.exists(os.path.join(c.current_folder, "sub", "pkg"))

        # Same for 'workspace add --ref'
        c2 = TestClient(servers=t.servers)
        c2.save({"conanws.yml": "",
                 "sub/placeholder.txt": ""})
        with c2.chdir("sub"):
            c2.run("workspace add --ref=pkg/0.1")
        assert "name = 'pkg'" in c2.load("pkg/conanfile.py")
        assert not os.path.exists(os.path.join(c2.current_folder, "sub", "pkg"))

    def test_open_missing_respects_workspace_path(self):
        # The workspace paths use a custom folder name and a nested subfolder;
        # 'workspace open' with no args must clone into those exact paths.
        t = TestClient(default_server_user=True)
        t.save({"pkga/conanfile.py": GenConanfile("pkga", "0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1")})
        t.run("create pkga")
        t.run("create pkgb")
        t.run("upload * -r=default -c")

        c = TestClient(servers=t.servers)
        c.save({"conanws.yml": textwrap.dedent("""\
                    packages:
                      - path: custom_a
                        ref: pkga/0.1
                      - path: libs/nested_b
                        ref: pkgb/0.1
                    """)})
        c.run("workspace open")
        assert "name = 'pkga'" in c.load("custom_a/conanfile.py")
        assert "name = 'pkgb'" in c.load("libs/nested_b/conanfile.py")
        # No stray default-named folders were created
        assert not os.path.exists(os.path.join(c.current_folder, "pkga"))
        assert not os.path.exists(os.path.join(c.current_folder, "pkgb"))

    def test_open_and_add_folder_argument(self):
        # '--folder' places the clone at a workspace-root-relative path,
        # including subfolders. Applies to both 'open <ref>' and 'add --ref'.
        t = TestClient(default_server_user=True)
        t.save({"conanfile.py": GenConanfile("pkg", "0.1")})
        t.run("create .")
        t.run("upload * -r=default -c")

        c = TestClient(servers=t.servers)
        c.save({"conanws.yml": ""})
        c.run("workspace open pkg/0.1 --folder=libs/mypkg")
        assert "name = 'pkg'" in c.load("libs/mypkg/conanfile.py")
        assert not os.path.exists(os.path.join(c.current_folder, "pkg"))

        # From a subfolder the target is still workspace-root-relative
        c.save({"sub/placeholder.txt": ""})
        with c.chdir("sub"):
            c.run("workspace open pkg/0.1 --folder=other/here")
        assert "name = 'pkg'" in c.load("other/here/conanfile.py")
        assert not os.path.exists(os.path.join(c.current_folder, "sub", "other"))

        # 'workspace add --ref' with --folder
        c2 = TestClient(servers=t.servers)
        c2.save({"conanws.yml": ""})
        c2.run("workspace add --ref=pkg/0.1 --folder=nested/leaf")
        assert "name = 'pkg'" in c2.load("nested/leaf/conanfile.py")
        c2.run("workspace info")
        assert "pkg/0.1" in c2.out
        assert "nested/leaf" in c2.out

    def test_folder_argument_validation(self):
        c = TestClient()
        c.save({"conanws.yml": ""})
        c.run("workspace open --folder=libs/mypkg", assert_error=True)
        assert "'--folder' requires a 'reference' argument" in c.out
        c.run("workspace add --folder=libs/mypkg", assert_error=True)
        assert "'--folder' requires '--ref'" in c.out
        # Absolute path is rejected
        abs_path = os.path.join(c.current_folder, "abs")
        c.run(f'workspace open pkg/0.1 --folder="{abs_path}"', assert_error=True)
        assert "'--folder' must be relative to the workspace root" in c.out
        # Escaping the workspace root is rejected
        c.run("workspace open pkg/0.1 --folder=../outside", assert_error=True)
        assert "'--folder' escapes the workspace root" in c.out

    def test_open_missing_folder_without_conanfile_raises(self):
        c = TestClient()
        c.save({"conanws.yml": textwrap.dedent("""\
                    packages:
                      - path: pkga
                        ref: pkga/0.1
                    """),
                "pkga/README.md": "not a conanfile"})
        c.run("workspace open", assert_error=True)
        assert "exists but does not contain a conanfile.py" in c.out

    def test_workspace_build_editables(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        c.save({"pkga/conanfile.py": GenConanfile("pkga", "0.1").with_build_msg("BUILD PKGA!"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_build_msg("BUILD PKGB!")
                                                                .with_requires("pkga/0.1")})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")

        c.run("install --requires=pkgb/0.1 --build=editable")
        c.assert_listed_binary({"pkga/0.1": ("da39a3ee5e6b4b0d3255bfef95601890afd80709",
                                             "EditableBuild"),
                                "pkgb/0.1": ("47a5f20ec8fb480e1c5794462089b01a3548fdc5",
                                             "EditableBuild")})
        assert "WARN: BUILD PKGA!" in c.out
        assert "WARN: BUILD PKGB!" in c.out


class TestComplete:
    def test_complete_add(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "pkga/conanfile.py": GenConanfile("pkga", "0.1"),
                "pkgx/conanfile.py": GenConanfile("pkgx", "0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/0.1"),
                "pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_requires("pkga/0.1",
                                                                               "pkgx/0.1"),
                "pkgd/conanfile.py": GenConanfile("pkgd", "0.1").with_requires("pkgb/0.1",
                                                                               "pkgc/0.1")})

        c.run("workspace complete")  # Does nothing, but it doesn't fail
        assert "There are no packages in this workspace, nothing to complete" in c.out
        c.run("workspace info")
        assert "packages: (empty)" in c.out

        for pkg in ("pkga", "pkgx", "pkgb", "pkgc", "pkgd"):
            c.run(f"export {pkg}")

        c.run("workspace add pkgd")
        c.run("workspace complete")  # Does nothing, but it doesn't fail
        assert "There are no intermediate packages to add to the workspace" in c.out
        c.run("workspace info")
        assert "pkgd/0.1" in c.out
        assert "pkga/0.1" not in c.out

        c.run("workspace add pkga")
        c.run("workspace install --build=missing", assert_error=True)
        assert "Workspace definition error. Package pkgb/0.1 in the Conan cache" in c.out
        c.run("workspace info")
        assert "pkgb/0.1" not in c.out
        assert "pkgc/0.1" not in c.out

        c.run("workspace complete")
        c.run("workspace info")
        assert "pkgb/0.1" in c.out
        assert "pkgc/0.1" in c.out
        assert "pkgx/0.1" not in c.out

    def test_complete_open(self):
        c = TestClient()
        c.save({"pkgx/conanfile.py": GenConanfile("pkgx", "0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/0.1"),
                "pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_requires("pkga/0.1",
                                                                               "pkgx/0.1")})

        for pkg in ("pkgx", "pkgb", "pkgc"):
            c.run(f"export {pkg}")

        c.save({"conanws.yml": "",
                "pkga/conanfile.py": GenConanfile("pkga", "0.1"),
                "pkgd/conanfile.py": GenConanfile("pkgd", "0.1").with_requires("pkgb/0.1",
                                                                               "pkgc/0.1")},
               clean_first=True)

        c.run("workspace add pkgd")
        c.run("workspace add pkga")
        c.run("workspace install --build=missing", assert_error=True)
        assert "Workspace definition error. Package pkgb/0.1 in the Conan cache" in c.out
        c.run("workspace info")
        assert "pkgb/0.1" not in c.out
        assert "pkgc/0.1" not in c.out

        c.run("workspace complete")
        c.run("workspace info")
        assert "pkgb/0.1" in c.out
        assert "pkgc/0.1" in c.out
        assert "pkgx/0.1" not in c.out

    @pytest.mark.parametrize("flip_order", [True, False])
    def test_complete_ordering(self, flip_order):
        """Ordering of packages in the workspace should not affect the complete command.

        See https://github.com/conan-io/conan/issues/20149
        """
        c = TestClient()
        c.save({"pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_requires("pkgb/0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/0.1"),
                "pkga/conanfile.py": GenConanfile("pkga", "0.1")})
        c.run("export pkgb")
        c.run("workspace init")
        if flip_order:
            c.run("workspace add pkga")
            c.run("workspace add pkgc")
        else:
            c.run("workspace add pkgc")
            c.run("workspace add pkga")
        c.run("workspace complete")
        c.run("workspace info")
        # This used not to be included due to the ordering of the packages in the workspace
        assert "pkgb/0.1" in c.out


class TestWorkspaceBuild:

    def test_build(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        c.save({"pkga/conanfile.py": GenConanfile("pkga", "0.1").with_build_msg("BUILD PKGA!"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_build_msg("BUILD PKGB!")
               .with_requires("pkga/0.1")})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace build")
        c.assert_listed_binary({"pkga/0.1": ("da39a3ee5e6b4b0d3255bfef95601890afd80709",
                                             "EditableBuild")})
        assert "WARN: BUILD PKGA!" in c.out
        assert "WARN: BUILD PKGB!" in c.out

        # It is also possible to build a specific package by path
        # equivalent to ``conan build <path> --build=editable``
        # This can be done even if it is not a product
        c.run("workspace build --pkg=pkgc/*", assert_error=True)
        assert "ERROR: There are no selected packages defined in the workspace" in c.out
        c.run("workspace build --pkg=pkgb/*")
        c.assert_listed_binary({"pkga/0.1": ("da39a3ee5e6b4b0d3255bfef95601890afd80709",
                                             "EditableBuild")})
        assert "WARN: BUILD PKGA!" in c.out
        assert "WARN: BUILD PKGB!" in c.out

        c.run("workspace build --pkg=pkga/*")
        assert "Calling build()" in c.out
        assert "WARN: BUILD PKGA!" in c.out

    def test_error_if_no_products(self):
        c = TestClient()
        c.save({"conanws.yml": ""})
        c.run("workspace build", assert_error=True)
        assert "ERROR: There are no selected packages defined in the workspace" in c.out

    def test_build_external_missing(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        c.save({"mymath/conanfile.py": GenConanfile("mymath", "0.1").with_build_msg("MyMATH!!"),
                "pkga/conanfile.py": GenConanfile("pkga", "0.1").with_build_msg("BUILD PKGA!")
                                                                .with_requires("mymath/0.1"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_build_msg("BUILD PKGB!")
               .with_requires("pkga/0.1")})
        c.run("export mymath")
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace build", assert_error=True)
        assert "ERROR: Missing prebuilt package for 'mymath/0.1'" in c.out
        c.run("workspace build --build=missing")
        assert "Workspace building external mymath/0.1" in c.out

    def test_workspace_build_missing_external_build_output(self):
        # Reproduces https://github.com/conan-io/conan/issues/19948
        c = TestClient()
        c.save({"conanws.yml": ""})

        c.save({
            "hello/conanfile.py": GenConanfile("hello", "1.0").with_build_msg("Building HELLO!"),
            "app/conanfile.py": GenConanfile("app", "1.0").with_build_msg("Building APP!")
                                                          .with_requires("hello/1.0"),
        })
        c.run("export hello")
        c.run("workspace add app")

        # Without --build=missing the workspace build must fail
        c.run("workspace build", assert_error=True)
        assert "Missing binary: hello" in c.out

        # With --build=missing, hello/1.0 must be built first, then app
        c.run("workspace build --build=missing")
        assert "Workspace building external hello/1.0" in c.out
        assert "WARN: Building HELLO!" in c.out  # binary was actually compiled
        assert "WARN: Building APP!" in c.out

    def test_workspace_build_missing_with_options(self):
        # Reproduces https://github.com/conan-io/conan/issues/19948
        c = TestClient()
        c.save({"conanws.yml": ""})

        c.save({
            "hello/conanfile.py": GenConanfile("hello", "1.0").with_shared_option(False),
            "app/conanfile.py": GenConanfile("app", "1.0").with_requires("hello/1.0")
                                                          .with_default_option("hello*:shared",
                                                                               True),
        })
        c.run("export hello")
        c.run("workspace add app")

        # Without --build=missing the workspace build must fail
        c.run("workspace build", assert_error=True)
        assert "Missing binary: hello" in c.out

        # With --build=missing, hello/1.0 must be built first, then app
        c.run("workspace build --build=missing")
        assert ('Command: install --requires=hello/1.0 --build=hello/1.0 '
                '-o="hello/1.0:shared=True"') in c.out
        assert "Workspace building external hello/1.0" in c.out

    def test_workspace_build_missing_with_options_test_requires(self):
        # Reproduces https://github.com/conan-io/conan/issues/19948
        c = TestClient()
        c.save({"conanws.yml": ""})

        c.save({
            "hello/conanfile.py": GenConanfile("hello", "1.0").with_shared_option(False),
            "pkg/conanfile.py": GenConanfile("pkg", "1.0").with_test_requires("hello/1.0"),
            "app/conanfile.py": GenConanfile("app", "1.0").with_requires("pkg/1.0")
                                                          .with_default_option("hello*:shared",
                                                                               True),
        })
        c.run("export hello")
        c.run("export pkg")
        c.run("workspace add app")

        # Without --build=missing the workspace build must fail
        c.run("workspace build", assert_error=True)
        assert "Missing binary: pkg" in c.out

        # With --build=missing, hello/1.0 must be built first, then app
        c.run("workspace build --build=missing")
        assert '-o="hello*:shared=True"' not in c.out
        assert "Workspace building external hello/1.0" in c.out

    def test_build_dynamic_name_version(self):
        conanfile = textwrap.dedent("""\
            from conan import ConanFile
            class MyConan(ConanFile):
                def build(self):
                    self.output.info(f"Building {self.name} AND {self.version}!!!")
            """)
        workspace = textwrap.dedent("""\
            import os
            from conan import Workspace

            class MyWorkspace(Workspace):
                def packages(self):
                    result = []
                    for f in os.listdir(self.folder):
                        if os.path.isdir(os.path.join(self.folder, f)):
                            result.append({"path": f, "ref": f"{f}/0.1",
                                           "output_folder": f"{f}/myout"})
                    return result
           """)
        c = TestClient()
        c.save({"conanws.py": workspace,
                "pkga/conanfile.py": conanfile})
        c.run("workspace info")
        assert "pkga/0.1" in c.out
        c.run("workspace build")
        assert "metadata" in os.listdir(os.path.join(c.current_folder, "pkga", "myout"))
        assert "Building pkga AND 0.1!!!" in c.out

    def test_build_with_external_editable_python_requires(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "ext/conanfile.py": GenConanfile("ext", "0.1").with_package_type("python-require"),
                "pkga/conanfile.py": GenConanfile("pkga", "0.1").with_python_requires("ext/0.1")
                })
        c.run("editable add ext")
        c.run("workspace add pkga")
        c.run("workspace build")
        c.assert_listed_binary({"pkga/0.1": ("8bca2eae7cd0d6b6da8d14f8c86069d89d265bd4",
                                             "EditableBuild")})
        c.assert_listed_require({"ext/0.1": "Editable"}, python=True)

    def test_build_with_external_editable(self):
        c = TestClient()
        c.save({"conanws.yml": "",
                "ext/conanfile.py": GenConanfile("ext", "0.1").with_build_msg("BUILD EXT!"),
                "pkga/conanfile.py": GenConanfile("pkga", "0.1").with_requires("ext/0.1")
                })
        c.run("editable add ext")
        c.run("workspace add pkga")
        c.run("workspace build")
        assert "WARN: BUILD EXT!" in c.out
        c.assert_listed_binary({"pkga/0.1": ("38f8a554b1b3c2cbb44321f0e731b3863359126c",
                                             "EditableBuild"),
                                "ext/0.1": ("da39a3ee5e6b4b0d3255bfef95601890afd80709",
                                            "EditableBuild")})

    def test_verbosity_propagated(self):
        # https://github.com/conan-io/conan/issues/20005
        c = TestClient()
        c.save({"conanws.yml": ""})

        pkga = textwrap.dedent("""\
            from conan import ConanFile
            class MyConan(ConanFile):
                name = "pkga"
                version = "0.1"
                def build(self):
                    self.output.info("INFO MSG!!")
                    self.output.warning("WARN MSG!!")
                    self.output.error("ERROR MSG!!")
                    self.output.verbose("VERBOSE MSG!!")
                """)
        c.save({"pkga/conanfile.py": pkga,
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/0.1")})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace build")
        assert "conanfile.py (pkga/0.1): VERBOSE MSG!!" not in c.out
        assert "INFO MSG!!" in c.out
        assert "WARN: WARN MSG!!" in c.out
        assert "ERROR: ERROR MSG!!" in c.out

        c.run("workspace build -vvv")
        assert "VERBOSE MSG!!" in c.out
        assert "INFO MSG!!" in c.out
        assert "WARN: WARN MSG!!" in c.out
        assert "ERROR: ERROR MSG!!" in c.out

        c.run("workspace build -vwarning")
        assert "VERBOSE MSG!!" not in c.out
        assert "INFO MSG!!" not in c.out
        assert "WARN: WARN MSG!!" in c.out
        assert "ERROR: ERROR MSG!!" in c.out


class TestNew:
    def test_new(self):
        # Very basic workspace for testing
        c = TestClient()
        c.run("new workspace")
        assert 'name = "liba"' in c.load("liba/conanfile.py")
        c.run("workspace info")
        assert "liba/0.1" in c.out
        assert "libb/0.1" in c.out
        assert "app1/0.1" in c.out

    def test_new_dep(self):
        c = TestClient()
        c.run("new workspace -d requires=dep/0.1")
        assert 'self.requires("dep/0.1")' in c.load("liba/conanfile.py")
        assert 'name = "liba"' in c.load("liba/conanfile.py")
        c.run("workspace info")
        assert "liba/0.1" in c.out
        assert "libb/0.1" in c.out
        assert "app1/0.1" in c.out


class TestMeta:
    def test_install(self):
        c = TestClient()
        c.save({"dep/conanfile.py": GenConanfile()})
        c.run("create dep --name=dep1 --version=0.1")
        c.run("create dep --name=dep2 --version=0.1")
        c.save({"conanws.yml": "",
                "liba/conanfile.py": GenConanfile("liba", "0.1").with_requires("dep1/0.1",
                                                                               "dep2/0.1"),
                "libb/conanfile.py": GenConanfile("libb", "0.1").with_requires("liba/0.1",
                                                                               "dep1/0.1")},
               clean_first=True)
        c.run("workspace add liba")
        c.run("workspace add libb")
        c.run("workspace super-install -g CMakeDeps -g CMakeToolchain -of=build "
              "--envs-generation=false")
        assert "Packages build order:\n    liba/0.1: liba\n    libb/0.1: libb" in c.out
        assert "Workspace conanws.py not found in the workspace folder, using default" in c.out
        files = os.listdir(os.path.join(c.current_folder, "build"))
        assert "conan_toolchain.cmake" in files
        assert "dep1-config.cmake" in files
        assert "dep2-config.cmake" in files
        assert "liba-config.cmake" not in files
        assert "libb-config.cmake" not in files
        assert "conanbuild.bat" not in files
        assert "conanbuild.sh" not in files

    def test_conanfilews_custom(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace

            class MyWs(ConanFile):
                settings = "arch", "build_type"
                generators = "MSBuildDeps"

                def generate(self):
                    self.run("echo myhello world!!!!")

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)

        c.save({"dep/conanfile.py": GenConanfile("dep", "0.1"),
                "conanws.py": conanfilews})
        c.run("workspace add dep")
        c.run("workspace super-install -of=build")
        assert "myhello world!!!!" in c.out
        files = os.listdir(os.path.join(c.current_folder, "build"))
        assert "conandeps.props" in files

    def test_conanfilews_errors(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace
            class MyWs(ConanFile):
                requires = "dep/0.1"

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)

        c.save({"conanws.yml": "conanfilews: myconanfilews.py",
                "dep/conanfile.py": GenConanfile("dep", "0.1"),
                "conanws.py": conanfilews})
        c.run("workspace super-install", assert_error=True)
        assert "ERROR: There are no selected packages defined in the workspace" in c.out
        c.run("workspace add dep")
        c.run("workspace super-install", assert_error=True)
        assert "ERROR: Conanfile in conanws.py shouldn't have 'requires'" in c.out

    def test_install_partial(self):
        # If we want to install only some part of the workspace
        c = TestClient()
        c.save({"dep/conanfile.py": GenConanfile()})
        c.run("create dep --name=dep1 --version=0.1")
        c.run("create dep --name=dep2 --version=0.1")
        c.save({"conanws.yml": "",
                "liba/conanfile.py": GenConanfile("liba", "0.1").with_requires("dep1/0.1"),
                "libb/conanfile.py": GenConanfile("libb", "0.1").with_requires("liba/0.1"),
                "libc/conanfile.py": GenConanfile("libc", "0.1").with_requires("libb/0.1",
                                                                               "dep2/0.1")},
               clean_first=True)
        c.run("workspace add liba")
        c.run("workspace add libb")
        c.run("workspace add libc")
        for arg in ("--pkg=libb/*", "--pkg=libb/* --pkg=liba/*"):
            c.run(f"workspace super-install {arg} -g CMakeDeps -of=build")
            assert "dep1/0.1" in c.out
            assert "dep2/0.1" not in c.out
            assert "libc/0.1" not in c.out
            files = os.listdir(os.path.join(c.current_folder, "build"))
            assert "dep1-config.cmake" in files
            assert "dep2-config.cmake" not in files

    def test_workspace_options(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace
            class MyWs(ConanFile):
                settings = "arch", "build_type"
                options = {"myoption": [1, 2, 3]}
                def generate(self):
                    self.output.info(f"Generating with my option {self.options.myoption}!!!!")

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)

        c.save({"dep/conanfile.py": GenConanfile("dep", "0.1"),
                "conanws.py": conanfilews})
        c.run("workspace add dep")
        c.run("workspace super-install -of=build")
        assert "Generating with my option None!!!!" in c.out
        c.run("workspace super-install -of=build -o *:myoption=1")
        assert "Generating with my option 1!!!!" in c.out

    def test_workspace_common_shared_options(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace
            class MyWs(ConanFile):
                settings = "os"
                options = {"shared": [True, False],
                           "fPIC": [True, False]}
                default_options = {"shared": False, "fPIC": True}
                implements = "auto_shared_fpic"

                def generate(self):
                    self.output.info(f"OS={self.settings.os}!!!!")
                    self.output.info(f"shared={self.options.shared}!!!!")
                    self.output.info(f"fPIC={self.options.get_safe('fPIC')}!!!!")

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)

        c.save({"dep/conanfile.py": GenConanfile("dep", "0.1"),
                "conanws.py": conanfilews})
        c.run("workspace add dep")
        c.run("workspace super-install -of=build -s os=Windows")
        assert "OS=Windows!!!!" in c.out
        assert "shared=False!!!!" in c.out
        assert "fPIC=None!!!!" in c.out
        c.run("workspace super-install -of=build -s os=Linux -o *:shared=True")
        assert "OS=Linux!!!!" in c.out
        assert "shared=True!!!!" in c.out
        assert "fPIC=None!!!!" in c.out
        c.run("workspace super-install -of=build -s os=Linux -o *:shared=False")
        assert "OS=Linux!!!!" in c.out
        assert "shared=False!!!!" in c.out
        assert "fPIC=True!!!!" in c.out

    def test_workspace_pkg_options(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace

            class MyWs(ConanFile):
                settings = "arch", "build_type"
                def generate(self):
                    for pkg, dep in self.workspace_packages.items():
                        for k, v in dep.options.items():
                            self.output.info(f"Generating with opt {pkg}:{k}={v}!!!!")

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)

        c.save({"dep/conanfile.py": GenConanfile("dep", "0.1").with_option("myoption", [1, 2, 3]),
                "conanws.py": conanfilews})
        c.run("workspace add dep")
        c.run("workspace super-install -of=build")
        assert "Generating with opt dep/0.1:myoption=None!!!!" in c.out
        c.run("workspace super-install -of=build -o *:myoption=1")
        assert "Generating with opt dep/0.1:myoption=1!!!!" in c.out

    def test_apply_conf_pattern(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace

            class MyWs(ConanFile):
                name = "mywspkg"
                def generate(self):
                    self.output.info(f'Generating with conf {self.conf.get("user:myconf")}!!')

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)

        c.save({"dep/conanfile.py": GenConanfile("dep", "0.1"),
                "conanws.py": conanfilews})
        c.run("workspace add dep")
        c.run("workspace super-install -c user:myconf=myvalue123")
        assert "Generating with conf myvalue123!!" in c.out
        c.run("workspace super-install -c &:user:myconf=myvalue123")
        assert "Generating with conf myvalue123!!" in c.out
        c.run("workspace super-install -c mywspkg*:user:myconf=myvalue123")
        assert "Generating with conf myvalue123!!" in c.out

    def test_workspace_pkg_definitions(self):
        c = TestClient()
        conanfilews = textwrap.dedent("""
            from conan import ConanFile
            from conan import Workspace
            from conan.tools.cmake import CMakeToolchain

            class MyWs(ConanFile):
                settings = "arch", "build_type"
                def generate(self):
                    tc = CMakeToolchain(self)
                    for ref, dep in self.workspace_packages.items():
                        dep.configure_toolchain(tc)
                    tc.generate()

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
            """)
        dep = textwrap.dedent("""
            from conan import ConanFile
            class Dep(ConanFile):
                name = "dep"
                version = "1.2.3"

                def configure_toolchain(self, tc):
                    tc.preprocessor_definitions["DEP_SOME_DEFINITION"] = self.version

                def generate(self):
                    tc = CMakeToolchain(self)
                    self.configure_toolchain(tc)
                    tc.generate()
            """)
        pkg = textwrap.dedent("""
            from conan import ConanFile
            class Dep(ConanFile):
                name = "pkg"
                version = "2.3.4"

                def configure_toolchain(self, tc):
                    tc.preprocessor_definitions["SOME_PKG_DEFINE"] = self.version

                def generate(self):
                    tc = CMakeToolchain(self)
                    self.configure_toolchain(tc)
                    tc.generate()
            """)
        c.save({"dep/conanfile.py": dep,
                "pkg/conanfile.py": pkg,
                "conanws.py": conanfilews})
        c.run("workspace add dep")
        c.run("workspace add pkg")
        c.run("workspace super-install")
        tc = c.load("conan_toolchain.cmake")
        assert 'add_compile_definitions("SOME_PKG_DEFINE=2.3.4")' in tc
        assert 'add_compile_definitions("DEP_SOME_DEFINITION=1.2.3")' in tc

    def test_intermediate_non_editable(self):
        c = TestClient()

        c.save({"liba/conanfile.py": GenConanfile("liba", "0.1"),
                "libb/conanfile.py": GenConanfile("libb", "0.1").with_requires("liba/0.1"),
                "libc/conanfile.py": GenConanfile("libc", "0.1").with_requires("libb/0.1")})

        c.run("workspace init")
        c.run("workspace add liba")
        c.run("export libb")
        c.run("workspace add libc")
        c.run("workspace super-install", assert_error=True)
        assert ("Workspace definition error. Package libb/0.1 in the Conan cache "
                "has dependencies to packages in the workspace: [liba/0.1]") in c.out

    def test_install_create_use_lockfile(self):
        c = TestClient()
        c.save({"dep/conanfile.py": GenConanfile(),
                "ws/conanws.yml": "",
                "ws/liba/conanfile.py": GenConanfile("liba").with_requires("dep1/[*]", "dep2/[*]"),
                "ws/libb/conanfile.py": GenConanfile("libb").with_requires("liba/[*]", "dep1/[*]")},
               )
        c.run("create dep --name=dep1 --version=0.1")
        c.run("create dep --name=dep2 --version=0.1")
        with c.chdir("ws"):
            c.run("workspace add liba --version=0.1")
            c.run("workspace add libb --version=0.1")
            c.run("workspace super-install --lockfile-out=ws.lock")
            lock = json.loads(c.load("ws.lock"))
        refs = [RecipeReference.loads(r).repr_notime() for r in lock["requires"]]
        # Liba and libb are NOT in the lockfile for this
        assert refs == ['libb/0.1',
                        'liba/0.1',
                        'dep2/0.1#4d670581ccb765839f2239cc8dff8fbd',
                        'dep1/0.1#4d670581ccb765839f2239cc8dff8fbd']
        c.run("create dep --name=dep1 --version=0.2")
        c.run("create dep --name=dep2 --version=0.2")
        with c.chdir("ws"):
            c.run("workspace super-install --lockfile=ws.lock")
            assert "dep1/0.1" in c.out
            assert "dep2/0.1" in c.out
            assert "dep1/0.2" not in c.out
            assert "dep2/0.2" not in c.out

            # bump the workspace versions themselves
            c.run("workspace add liba --version=0.2")
            assert "Workspace 'ws': WARN: Package liba already exists, updating" in c.out
            c.run("workspace add libb --version=0.2")

            c.run("workspace super-install --lockfile=ws.lock", assert_error=True)
            assert "ERROR: Requirement 'liba/0.2' not in lockfile 'requires'" in c.out

            c.run("workspace super-install --lockfile=ws.lock --lockfile-partial "
                  "--lockfile-clean --lockfile-out=ws2.lock")
            assert "dep1/0.1" in c.out
            assert "dep2/0.1" in c.out
            lock = json.loads(c.load("ws2.lock"))
            refs = [RecipeReference.loads(r).repr_notime() for r in lock["requires"]]
            # Liba and libb are NOT in the lockfile for this
            assert refs == ['libb/0.2',
                            'liba/0.2',
                            'dep2/0.1#4d670581ccb765839f2239cc8dff8fbd',
                            'dep1/0.1#4d670581ccb765839f2239cc8dff8fbd']

    def test_deployers_json(self):
        c = TestClient()
        dep = textwrap.dedent("""
            import os
            from conan.tools.files import save
            from conan import ConanFile
            class Dep(ConanFile):
                name = "dep"
                version = "1.0"

                def package(self):
                    save(self, os.path.join(self.package_folder, "myfile.txt"), "content")
            """)
        pkg = textwrap.dedent("""
            import os
            from conan.tools.files import save
            from conan import ConanFile
            class Dep(ConanFile):
                name = "pkg"
                version = "1.0"
                requires = "dep/1.0"

                def package(self):
                    save(self, os.path.join(self.package_folder, "myfile.txt"), "content")
            """)
        c.save({"dep/conanfile.py": dep,
                "pkg/conanfile.py": pkg})
        c.run("workspace init")
        c.run("create dep")
        c.run("workspace add pkg")
        c.run("workspace super-install --format=json --deployer=full_deploy")
        graph = json.loads(c.stdout)
        # Only 1 node, pkg is not a node in the graph!
        assert graph["graph"]["nodes"]["1"]["name"] == "dep"
        deploy_folder = os.path.join(c.current_folder, "full_deploy", "host")
        folders = os.listdir(deploy_folder)
        assert "dep" in folders
        assert "pkg" not in folders
        assert os.path.isfile(os.path.join(deploy_folder, "dep", "1.0", "myfile.txt"))

    def test_customize_generator_per_package(self):
        # https://github.com/conan-io/conan/issues/19326
        c = TestClient()

        pkg = GenConanfile("pkg", "0.1")
        workspace = textwrap.dedent("""\
            from conan import Workspace, ConanFile

            class MyWs(ConanFile):
                pass

            class Ws(Workspace):
                def root_conanfile(self):
                    return MyWs
           """)
        c.save({"pkg/conanfile.py": pkg,
                "conanws.py": workspace})
        c.run("workspace add pkg")
        c.run("workspace super-install -c acme*:tools.cmake.cmaketoolchain:generator=Ninja")
        # It no longer crashes
        assert "Install finished successfully" in c.out

    def test_link_libraries_workspace_different_context(self):
        # https://github.com/conan-io/conan/issues/20304
        # Ensure that host context is preferred when both host and build context are present in the workspace
        c = TestClient()
        workspace = textwrap.dedent("""
            from conan import ConanFile, Workspace
            from conan.tools.cmake import CMakeConfigDeps

            class MyWs(ConanFile):
                settings = "build_type"
                def generate(self):
                    CMakeConfigDeps(self).generate()

            class MyWorkspace(Workspace):
                def root_conanfile(self):
                    return MyWs
                def packages(self):
                    return [{"path": "core", "ref": "core/1.0"},
                            {"path": "app", "ref": "app/1.0"}]
            """)
        c.save({"leaf/conanfile.py": GenConanfile("leaf", "1.0"),
                "wrapper/conanfile.py": GenConanfile("wrapper", "1.0").with_requires("leaf/1.0"),
                "core/conanfile.py": GenConanfile("core", "1.0").with_requires("leaf/1.0"),
                "app/conanfile.py": GenConanfile("app", "1.0")
                                    .with_requires("wrapper/1.0")
                                    .with_tool_requires("core/1.0"),
                "conanws.py": workspace})
        c.run("create leaf")
        c.run("create wrapper")
        c.run("workspace super-install")
        assert "Using the host context node" in c.out

        # "wrapper" is a regular (non-editable) package that requires "leaf" directly,
        # so its generated target file must link against it
        wrapper_targets = c.load("wrapper-Targets-release.cmake")
        assert "leaf::leaf" in wrapper_targets

    def test_link_libraries_different_visibility(self):
        c = TestClient()
        workspace = textwrap.dedent("""
                    from conan import ConanFile, Workspace
                    from conan.tools.cmake import CMakeConfigDeps

                    class MyWs(ConanFile):
                        settings = "build_type"
                        def generate(self):
                            CMakeConfigDeps(self).generate()

                    class MyWorkspace(Workspace):
                        def root_conanfile(self):
                            return MyWs
                        def packages(self):
                            return [{"path": "app", "ref": "app/1.0"},
                                    {"path": "core", "ref": "core/1.0"}]
                    """)
        c.save({"leaf/conanfile.py": GenConanfile("leaf"),
                "wrapper/conanfile.py": GenConanfile("wrapper", "1.0").with_requirement("leaf/1.0"),
                "core/conanfile.py": GenConanfile("core", "1.0").with_requirement("leaf/2.0", visible=False),
                "app/conanfile.py": GenConanfile("app", "1.0")
               .with_requires("wrapper/1.0")
               .with_requires("core/1.0"),
                "conanws.py": workspace})
        c.run("create leaf --version=1.0")
        c.run("create leaf --version=2.0")
        c.run("create wrapper")
        c.run("workspace super-install")
        assert "Using the visible node" in c.out

        leaf_config = c.load("leaf-config.cmake")
        assert 'leaf_VERSION_STRING "1.0"' in leaf_config

    def test_link_libraries_editable_private_version_ambiguous(self):
        # https://github.com/conan-io/conan/issues/20304
        # Known, accepted trade-off (not a bug to fix): "core" and "other" are two
        # unrelated editables, each with its own *private* (visible=False) dependency
        # on a different version of "leaf". Neither requirement is "the visible one",
        # so the visible-vs-invisible tie-break does not apply here: there is no rule
        # at all, whichever happens to be processed last silently wins, and (unlike the
        # visible-vs-invisible and host-vs-build cases) NO warning is emitted. The
        # monolithic build still only generates ONE find_package() resolution for
        # "leaf", so one of "core"/"other" is silently pointed at the wrong version of
        # its own private dependency. See test_super_build_private_version_ambiguous in
        # test/functional/workspace/test_workspace.py for this same scenario proven at
        # the actual CMake/find_package level.
        c = TestClient()
        workspace = textwrap.dedent("""
            from conan import ConanFile, Workspace
            from conan.tools.cmake import CMakeConfigDeps

            class MyWs(ConanFile):
                settings = "build_type"
                def generate(self):
                    CMakeConfigDeps(self).generate()

            class MyWorkspace(Workspace):
                def root_conanfile(self):
                    return MyWs
                def packages(self):
                    return [{"path": "core", "ref": "core/1.0"},
                            {"path": "other", "ref": "other/1.0"}]
            """)
        c.save({"leaf/conanfile.py": GenConanfile("leaf"),
                "core/conanfile.py": GenConanfile("core", "1.0").with_requirement("leaf/1.0", visible=False),
                "other/conanfile.py": GenConanfile("other", "1.0").with_requirement("leaf/2.0", visible=False),
                "conanws.py": workspace})
        c.run("create leaf --version=1.0")
        c.run("create leaf --version=2.0")
        c.run("workspace super-install")
        # Neither tie-break condition applies: no warning at all is emitted, unlike the
        # visible-vs-invisible and host-vs-build cases above.
        assert "Using the visible node" not in c.out
        assert "Using the host context node" not in c.out

        # Only ONE find_package(leaf) resolution exists for the whole monolithic
        # build. "other" happens to win here (an accident of processing order, not a
        # deliberate rule): "core"'s own private "leaf/1.0" silently disappears, and if
        # "core" itself called find_package(leaf), it would get "2.0" instead.
        leaf_config = c.load("leaf-config.cmake")
        assert 'leaf_VERSION_STRING "2.0"' in leaf_config
        assert 'leaf_VERSION_STRING "1.0"' not in leaf_config

    def test_two_editables_same_name_different_version(self):
        # https://github.com/conan-io/conan/issues/20304
        # Unlike the ambiguous-private-dependency case above, having TWO editables
        # share the same name ("leaf", at different versions, required privately by
        # "core" and "other" respectively) is NOT silently resolved: it is rejected
        # loudly. "workspace super-install" always requires every editable at the top
        # level, so "leaf/1.0" and "leaf/2.0" collide as top-level requirements
        # immediately, before any collapsing or generation even happens.
        c = TestClient()
        workspace = textwrap.dedent("""
            from conan import ConanFile, Workspace
            from conan.tools.cmake import CMakeConfigDeps

            class MyWs(ConanFile):
                settings = "build_type"
                def generate(self):
                    CMakeConfigDeps(self).generate()

            class MyWorkspace(Workspace):
                def root_conanfile(self):
                    return MyWs
                def packages(self):
                    return [{"path": "leaf_v1", "ref": "leaf/1.0"},
                            {"path": "leaf_v2", "ref": "leaf/2.0"},
                            {"path": "core", "ref": "core/1.0"},
                            {"path": "other", "ref": "other/1.0"}]
            """)
        c.save({"leaf_v1/conanfile.py": GenConanfile("leaf", "1.0"),
                "leaf_v2/conanfile.py": GenConanfile("leaf", "2.0"),
                "core/conanfile.py": GenConanfile("core", "1.0").with_requirement("leaf/1.0", visible=False),
                "other/conanfile.py": GenConanfile("other", "1.0").with_requirement("leaf/2.0", visible=False),
                "conanws.py": workspace})
        c.run("workspace super-install", assert_error=True)
        assert "Duplicated requirement: leaf/2.0" in c.out

        # But that guard is an accident of how the top-level requires happen to be
        # built, not a deliberate check: filtering which packages become top-level
        # requirements sidesteps it, since "leaf" is then only reached transitively
        # (once via "core", once via "other"). Conan accepts this silently: both
        # editable "leaf" nodes coexist in the graph side by side, with no warning at
        # all. It is the FetchContent-based monolithic CMakeLists.txt that ultimately
        # can't cope with it - see test_super_build_two_editables_same_name in
        # test/functional/workspace/test_workspace.py.
        c.run("workspace super-install --pkg=core/1.0 --pkg=other/1.0")
        assert "leaf/1.0 - Editable" in c.out
        assert "leaf/2.0 - Editable" in c.out


def test_workspace_with_local_recipes_index():
    c3i_folder = temp_folder()
    recipes_folder = os.path.join(c3i_folder, "recipes")
    zlib_config = textwrap.dedent("""
       versions:
         "1.2.11":
           folder: all
       """)
    save_files(recipes_folder, {"zlib/config.yml": zlib_config,
                                "zlib/all/conanfile.py": str(GenConanfile("zlib")),
                                "zlib/all/conandata.yml": ""})

    c = TestClient()
    c.save({".conanrc": 'conan_home=deps\n'})
    c.run(f'remote add local "{c3i_folder}"')

    c.run("list zlib/1.2.11#* -r=local")
    assert "zlib/1.2.11" in c.out  # It doesn't crash
    c.run("list zlib/1.2.11#*")
    assert "zlib/1.2.11" not in c.out


class TestClean:
    def test_clean(self):
        # Using cmake_layout, we can clean the build folders
        c = TestClient()
        c.save({"conanws.yml": "name: my_workspace"})
        pkga = GenConanfile("pkga", "0.1").with_settings("build_type")
        pkgb = GenConanfile("pkgb", "0.1").with_requires("pkga/0.1").with_settings("build_type")
        c.save({"pkga/conanfile.py": pkga,
                "pkgb/conanfile.py": pkgb,
                "pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_requires("pkgb/0.1")})
        c.run("workspace add pkga -of=build/pkga")
        c.run("workspace add pkgb -of=build/pkgb")
        c.run("workspace add pkgc")
        c.run("workspace build")
        assert os.path.exists(os.path.join(c.current_folder, "build", "pkga"))
        assert os.path.exists(os.path.join(c.current_folder, "build", "pkgb"))
        c.run("workspace clean")
        assert "Workspace 'my_workspace': Removing pkga/0.1 output folder" in c.out
        assert "Workspace 'my_workspace': Removing pkgb/0.1 output folder" in c.out
        assert "Editable pkgc/0.1 doesn't have an output_folder defined" in c.out
        assert not os.path.exists(os.path.join(c.current_folder, "build", "pkga"))
        assert not os.path.exists(os.path.join(c.current_folder, "build", "pkgb"))

    def test_custom_clean(self):
        conanfilews = textwrap.dedent("""
            from conan import Workspace

            class Ws(Workspace):
                def name(self):
                    return "my_workspace"
                def clean(self):
                    self.output.info("MY CLEAN!!!!")
            """)
        c = TestClient()
        c.save({"conanws.py": conanfilews})
        c.run("workspace clean")
        assert "Workspace 'my_workspace': MY CLEAN!!!" in c.out


def test_relative_paths():
    # This is using the meta-project
    c = TestClient()
    c.run("new cmake_lib -d name=liba --output=liba")
    c.run("new cmake_exe -d name=app1 -d requires=liba/0.1 --output=app1")
    c.run("new cmake_lib -d name=libb --output=other/libb")
    c.run("new cmake_exe -d name=app2 -d requires=libb/0.1 --output=other/app2")
    c.run("workspace init mywks")
    c.run("workspace init otherwks")
    # cd mywks
    with c.chdir("mywks"):
        c.run("workspace add ../liba")
        c.run("workspace add ../app1")
        c.run("workspace info")
        expected = textwrap.dedent("""\
        packages
          - path: ../liba
            ref: liba/0.1
          - path: ../app1
            ref: app1/0.1
        """)
        assert expected in c.out
        c.run("graph info --requires=app1/0.1")
        c.assert_listed_require({"app1/0.1": "Editable", "liba/0.1": "Editable"})
    # cd otherwks
    with c.chdir("otherwks"):
        c.run("workspace add ../other/libb")
        c.run("workspace add ../other/app2")
        c.run("workspace info")
        expected = textwrap.dedent("""\
        packages
          - path: ../other/libb
            ref: libb/0.1
          - path: ../other/app2
            ref: app2/0.1
        """)
        assert expected in c.out
        c.run("graph info --requires=app2/0.1")
        c.assert_listed_require({"app2/0.1": "Editable", "libb/0.1": "Editable"})


def test_host_build_require():
    c = TestClient()
    protobuf = textwrap.dedent("""\
        from conan import ConanFile
        from conan.tools.files import save, copy
        class Protobuf(ConanFile):
            name = "protobuf"
            version = "0.1"
            settings = "os"

            def layout(self):
                self.folders.build = f"mybuild/folder_{self.settings.os}"
                self.cpp.build.bindirs = ["."]

            def build(self):
                save(self, "myprotobuf.txt", f"MYOS={self.settings.os}!!!")

            def package(self):
                copy(self, "myprotobuf.txt", src=self.build_folder, dst=self.package_folder)

            def package_info(self):
                self.cpp_info.bindirs = ["."]
        """)
    app = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.files import load
        class Protobuf(ConanFile):
            name = "app"
            version = "0.1"
            requires = "protobuf/0.1"
            tool_requires = "protobuf/0.1"

            def build(self):
                binhost = self.dependencies.host["protobuf"].cpp_info.bindir
                binbuild = self.dependencies.build["protobuf"].cpp_info.bindir
                host = load(self, os.path.join(binhost, "myprotobuf.txt"))
                build = load(self, os.path.join(binbuild, "myprotobuf.txt"))
                self.output.info(f"BUILDING WITH BINHOST: {host}")
                self.output.info(f"BUILDING WITH BINBUILD: {build}")
        """)
    c.save({"protobuf/conanfile.py": protobuf,
            "app/conanfile.py": app})
    c.run("workspace init .")
    c.run("workspace add protobuf")
    c.run("workspace add app")
    c.run("install app --build=editable -s:b os=Linux -s:h os=Windows")

    assert c.load("protobuf/mybuild/folder_Linux/myprotobuf.txt") == "MYOS=Linux!!!"
    assert c.load("protobuf/mybuild/folder_Windows/myprotobuf.txt") == "MYOS=Windows!!!"

    shutil.rmtree(os.path.join(c.current_folder, "protobuf", "mybuild"))
    assert not os.path.exists(os.path.join(c.current_folder, "protobuf", "mybuild"))
    c.run("workspace build -s:b os=Linux -s:h os=Windows")
    assert "BUILDING WITH BINHOST: MYOS=Windows!!!" in c.out
    assert "BUILDING WITH BINBUILD: MYOS=Linux!!!" in c.out
    assert c.load("protobuf/mybuild/folder_Linux/myprotobuf.txt") == "MYOS=Linux!!!"
    assert c.load("protobuf/mybuild/folder_Windows/myprotobuf.txt") == "MYOS=Windows!!!"

    shutil.rmtree(os.path.join(c.current_folder, "protobuf", "mybuild"))
    assert not os.path.exists(os.path.join(c.current_folder, "protobuf", "mybuild"))
    c.run("workspace create -s:b os=Linux -s:h os=Windows")
    assert "BUILDING WITH BINHOST: MYOS=Windows!!!" in c.out
    assert "BUILDING WITH BINBUILD: MYOS=Linux!!!" in c.out


class TestCreate:
    def test_create(self):
        c = TestClient(default_server_user=True)
        c.save({"conanfile.py": GenConanfile("zlib", "0.1").with_build_msg("BUILD ZLIB!")})
        c.run("export .")
        c.save({"conanws.yml": ""}, clean_first=True)
        c.save({"pkga/conanfile.py": GenConanfile("pkga", "0.1").with_requires("zlib/0.1")
                                                                .with_build_msg("BUILD PKGA!"),
                "pkga/test_package/conanfile.py": GenConanfile().with_test("pass"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_build_msg("BUILD PKGB!")
               .with_requires("pkga/0.1"),
                "pkgb/test_package/conanfile.py": GenConanfile().with_test("pass"),
                "pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_build_msg("BUILD PKGC!")
               .with_requires("pkgb/0.1"),
                "pkgc/test_package/conanfile.py": GenConanfile().with_test("pass"),
                })
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace add pkgc")
        c.run("workspace create --build=zlib/*")
        assert str(c.out).count("WARN: BUILD ZLIB!") == 1
        assert str(c.out).count("WARN: BUILD PKGA!") == 1
        assert str(c.out).count("WARN: BUILD PKGB!") == 1
        assert str(c.out).count("WARN: BUILD PKGC!") == 1
        assert "pkga/0.1 (test package): Running test()" in c.out
        assert "pkgb/0.1 (test package): Running test()" in c.out
        assert "pkgc/0.1 (test package): Running test()" in c.out

        # A second conan workspace create will not re-build
        c.run("workspace create")
        assert "WARN: BUILD ZLIB!" not in c.out
        assert "WARN: BUILD PKGA!" not in c.out
        assert "WARN: BUILD PKGB!" not in c.out
        assert "WARN: BUILD PKBC!" not in c.out
        assert "pkga/0.1 (test package): Running test()" not in c.out
        assert "pkgb/0.1 (test package): Running test()" not in c.out
        assert "pkgc/0.1 (test package): Running test()" not in c.out

        c.run("upload zlib/* -r=default -c")
        c.run("remove zlib/* -c")
        c.run("remove pkgc/* -c")
        c.run("workspace create")
        assert "WARN: BUILD ZLIB!" not in c.out
        assert "WARN: BUILD PKGC!" in c.out

    def test_create_dynamic_name(self):
        workspace = textwrap.dedent("""\
            import os
            from conan import Workspace

            class MyWorkspace(Workspace):
                def packages(self):
                    result = []
                    for f in os.listdir(self.folder):
                        if os.path.isdir(os.path.join(self.folder, f)):
                            result.append({"path": f, "ref": f"{f}/0.1"})
                    return result
           """)
        c = TestClient()
        c.save({"conanws.py": workspace,
                "pkga/conanfile.py": GenConanfile()})
        c.run("workspace info")
        assert "pkga/0.1" in c.out
        c.run("workspace create")
        assert "Workspace create pkga/0.1" in c.out

    def test_create_pkg_builds_workspace_dependency(self):
        # --pkg selecting only a consumer also creates its workspace dependencies without binary
        c = TestClient()
        c.save({"pkga/conanfile.py": GenConanfile("pkga", "0.1").with_build_msg("BUILD PKGA!"),
                "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/0.1")
               .with_build_msg("BUILD PKGB!")})
        c.run("workspace init .")
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace create --pkg=pkgb/*")
        assert "WARN: BUILD PKGA!" in c.out
        assert "WARN: BUILD PKGB!" in c.out

    def test_host_build_require(self):
        c = TestClient()
        protobuf = textwrap.dedent("""\
            from conan import ConanFile
            class Protobuf(ConanFile):
                name = "protobuf"
                version = "0.1"
                settings = "os"

                def build(self):
                    self.output.info(f"Building for: {self.settings.os}!!!")
            """)
        app = textwrap.dedent("""\
            from conan import ConanFile
            class Protobuf(ConanFile):
                name = "app"
                version = "0.1"
                requires = "protobuf/0.1"
                tool_requires = "protobuf/0.1"
            """)
        c.save({"protobuf/conanfile.py": protobuf,
                "app/conanfile.py": app})
        c.run("workspace init .")
        c.run("workspace add protobuf")
        c.run("workspace add app")

        c.run("workspace create -s:b os=Linux -s:h os=Windows")

        assert "Building for: Windows!!!" in c.out
        assert "Building for: Linux!!!" in c.out

    def test_create_stops_on_build_error(self):
        # https://github.com/conan-io/conan/issues/20258
        c = TestClient()
        pkga = textwrap.dedent("""\
            from conan import ConanFile
            class Pkga(ConanFile):
                name = "pkga"
                version = "0.1"
                def build(self):
                    raise Exception("boom")
            """)
        pkgb = textwrap.dedent("""\
            from conan import ConanFile
            class Pkgb(ConanFile):
                name = "pkgb"
                version = "0.1"
                def requirements(self):
                    self.requires("pkga/0.1")
                def build(self):
                    self.output.warning("BUILD PKGB SHOULD NOT HAPPEN")
            """)
        c.save({"conanws.yml": "",
                "pkga/conanfile.py": pkga,
                "pkgb/conanfile.py": pkgb})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace create", assert_error=True)
        assert "Error in build() method" in c.out
        assert "boom" in c.out
        # It must stop right after pkga's build fails, never attempting pkgb
        assert "Workspace create pkgb/0.1" not in c.out
        assert "BUILD PKGB SHOULD NOT HAPPEN" not in c.out
        assert "Missing binary" not in c.out


class TestSource:
    def test_source(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        pkga = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkga"
                version = "0.1"
                def source(self):
                    self.output.info("Executing SOURCE!!!")
            """)
        pkgb = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkgb"
                version = "0.1"
                requires = "pkga/0.1"
                def source(self):
                    self.output.info("Executing SOURCE!!!")
            """)
        pkgc = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkgc"
                version = "0.1"
                requires = "pkgb/0.1"
                def source(self):
                    self.output.info("Executing SOURCE!!!")
            """)
        c.save({"pkga/conanfile.py": pkga,
                "pkgb/conanfile.py": pkgb,
                "pkgc/conanfile.py": pkgc})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace add pkgc")
        c.run("workspace source")
        assert "Getting sources for conanfile.py (pkga/0.1)" in c.out
        assert "Getting sources for conanfile.py (pkgb/0.1)" in c.out
        assert "Getting sources for conanfile.py (pkgc/0.1)" in c.out
        assert c.out.count("Executing SOURCE!!!") == 3


class TestInstall:
    def test_install(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class Package(ConanFile):
                name = "{}"
                version = "0.1"
                settings = "os", "build_type"
                {}
                generators = "CMakeToolchain"
            """)

        c.save({"pkga/conanfile.py": pkg.format("pkga", ''),
                "pkgb/conanfile.py": pkg.format("pkgb", 'requires="pkga/0.1"'),
                "pkgc/conanfile.py": pkg.format("pkgc", 'requires="pkgb/0.1"')})
        c.run("workspace add pkga")
        c.run("workspace add pkgb")
        c.run("workspace add pkgc")
        c.run("workspace install")
        assert "Generate step" in c.out
        assert "Generate step" in c.out
        assert "Generate step" in c.out
        assert str(c.out).count("CMakeToolchain generated: conan_toolchain.cmake") == 3

    def test_install_lockfile_out_error(self):
        # it is not possible to generate a lockfile for an orchestrated
        # "conan workspace install/build" command
        c = TestClient()
        c.save({"conanws.yml": ""})
        c.run("workspace install --lockfile-out=conan.lock", assert_error=True)
        assert "error: unrecognized arguments: --lockfile-out=conan.lock" in c.out

        c.run("workspace create --lockfile-out=conan.lock", assert_error=True)
        assert "error: unrecognized arguments: --lockfile-out=conan.lock" in c.out

    def test_install_with_lockfile(self):
        # https://github.com/conan-io/conan/issues/19891
        c = TestClient()
        c.run("workspace init .")
        c.save({"app/conanfile.py": GenConanfile("app", "1.0")})
        c.run("workspace add app")
        c.run("lock create app")
        c.run("workspace build --lockfile=app/conan.lock --lockfile-partial")
        # it doesn't fail

    def test_build_ignore_local_lockfiles(self):
        c = TestClient()
        c.save({"hello/conanfile.py": GenConanfile("hello", "0.1"),
                "app/conanfile.py": GenConanfile("app", "0.1").with_requires("hello/0.1")})
        c.run("export hello")
        c.run("lock create app")

        # make some kind of change in hello/conanfile.py
        c.save({"hello/conanfile.py": GenConanfile("hello", "0.1").with_class_attribute("v=1")})
        c.run("export hello")  # (new revision)

        # rm -rf hello/ (no longer needed)
        shutil.rmtree(os.path.join(c.current_folder, "hello"))
        c.run("workspace init .")
        c.run("workspace add app")
        c.run("workspace build --build=missing")
        assert "Using lockfile" not in c.out

        c.run("lock create --requires=app/0.1 --lockfile-out=conan.lock")
        c.run("workspace build --build=missing")
        assert "Using lockfile" in c.out

        c.run("workspace build --build=missing --lockfile=")
        assert "Using lockfile" not in c.out

    def test_build_use_auto_lockfile(self):
        c = TestClient()
        c.save({"hello/conanfile.py": GenConanfile("hello", "0.1"),
                "app/conanfile.py": GenConanfile("app", "0.1").with_requires("hello/0.1")})
        c.run("export hello")
        rev1 = c.exported_recipe_revision()
        # This is in the root workspace folder, so it is found automatically
        c.run("lock create app --lockfile-out=conan.lock")

        # make some kind of change in hello/conanfile.py
        c.save({"hello/conanfile.py": GenConanfile("hello", "0.1").with_class_attribute("v=1")})
        c.run("export hello")  # (new revision)
        rev2 = c.exported_recipe_revision()
        assert rev2 != rev1

        # rm -rf hello/ (no longer needed)
        shutil.rmtree(os.path.join(c.current_folder, "hello"))
        c.run("workspace init .")
        c.run("workspace add app")
        c.run("workspace build --build=missing --lockfile-partial")
        assert "Using lockfile" in c.out
        assert f"hello/0.1#{rev1}" in c.out
        assert rev2 not in c.out

    def test_install_stops_on_external_build_error(self):
        # https://github.com/conan-io/conan/issues/20258
        c = TestClient()
        c.save({"conanws.yml": ""})
        hello = textwrap.dedent("""\
            from conan import ConanFile
            class Hello(ConanFile):
                name = "hello"
                version = "0.1"
                def build(self):
                    raise Exception("boom")
            """)
        app = GenConanfile("app", "0.1").with_requires("hello/0.1").with_build_msg("APP BUILT!")
        c.save({"hello_src/conanfile.py": hello,
                "app/conanfile.py": app})
        c.run("export hello_src")
        c.run("workspace add app")
        c.run("workspace install --build=missing", assert_error=True)
        assert "Error in build() method" in c.out
        assert "boom" in c.out
        # It must stop right after hello's build fails, never attempting to install app
        # (which depends on it)
        assert "Workspace install: app/0.1" not in c.out
        assert "APP BUILT!" not in c.out
        assert "Missing binary" not in c.out


class TestDefaultLockfile:
    """ The default conan.lock is the one in the workspace root folder, not the one in its parent
    https://github.com/conan-io/conan/issues/20605
    """

    @pytest.mark.parametrize("cmd", ["install", "build", "super-install", "create"])
    @pytest.mark.parametrize("cwd", ["ws", "ws/pkga"])
    def test_root_lockfile(self, cmd, cwd):
        c = TestClient()
        c.save({"dep/conanfile.py": GenConanfile("dep")})
        for v in ("0.1", "0.2", "0.3"):
            c.run(f"create dep --version={v}")
        c.save({"ws/conanws.yml": "",
                "ws/pkga/conanfile.py": GenConanfile("pkga", "0.1").with_requires("dep/[*]")})
        c.run("lock add --requires=pkga/0.1 --requires=dep/0.1 --lockfile-out=ws/conan.lock")
        c.run("lock add --requires=pkga/0.1 --requires=dep/0.2 --lockfile-out=conan.lock")
        with c.chdir("ws"):
            c.run("workspace add pkga")

        with c.chdir(cwd):
            c.run(f"workspace {cmd}")
        root_lock = os.path.join(c.current_folder, "ws", "conan.lock")
        assert f"Using lockfile: '{root_lock}'" in c.out
        assert "dep/0.1" in c.out
        assert "dep/0.2" not in c.out
        assert "dep/0.3" not in c.out

    @pytest.mark.parametrize("cwd", ["ws", "ws/app"])
    def test_complete(self, cwd):
        c = TestClient()
        for v in ("0.1", "0.2", "0.3"):
            c.save({"mid/conanfile.py": GenConanfile("mid", v).with_requires("liba/0.1")})
            c.run("export mid")
        c.save({"ws/conanws.yml": "",
                "ws/liba/conanfile.py": GenConanfile("liba", "0.1"),
                "ws/app/conanfile.py": GenConanfile("app", "0.1").with_requires("mid/[*]")},
               clean_first=True)
        ws_refs = "--requires=app/0.1 --requires=liba/0.1"
        c.run(f"lock add {ws_refs} --requires=mid/0.1 --lockfile-out=ws/conan.lock")
        c.run(f"lock add {ws_refs} --requires=mid/0.2 --lockfile-out=conan.lock")
        with c.chdir("ws"):
            c.run("workspace add liba")
            c.run("workspace add app")

        with c.chdir(cwd):
            c.run("workspace complete")
        root_lock = os.path.join(c.current_folder, "ws", "conan.lock")
        assert f"Using lockfile: '{root_lock}'" in c.out
        assert "Adding to workspace mid/0.1" in c.out
        assert "mid/0.2" not in c.out
        assert "mid/0.3" not in c.out

    def test_create_ignores_package_lockfile(self):
        """ app/conan.lock locks an old revision of liba, which is a workspace package too
        https://github.com/conan-io/conan/issues/19894
        """
        c = TestClient()
        c.save({"ws/conanws.yml": "",
                "ws/liba/conanfile.py": GenConanfile("liba", "0.1"),
                "ws/app/conanfile.py": GenConanfile("app", "0.1").with_requires("liba/0.1")})
        c.run("export ws/liba")
        old_rev = c.exported_recipe_revision()
        c.run("lock create ws/app --lockfile-out=ws/app/conan.lock")
        assert old_rev in c.load("ws/app/conan.lock")
        c.save({"ws/liba/conanfile.py": GenConanfile("liba", "0.1").with_class_attribute("x=1")})
        with c.chdir("ws"):
            c.run("workspace add liba")
            c.run("workspace add app")
            c.run("workspace create")
        assert "Using lockfile" not in c.out
        assert old_rev not in c.out
        assert "Full package reference: app/0.1#" in c.out


def test_keep_core_conf():
    c = TestClient()
    myprofile = textwrap.dedent("""\
        [settings]
        os=FreeBSD
        arch=armv7
        """)
    conanfile = textwrap.dedent("""\
        from conan import ConanFile

        class Pkg(ConanFile):
            name = "pkga"
            version = "0.1"
            settings = "os", "arch"

            def generate(self):
                self.output.info(f"Generating!: {self.settings.os}-{self.settings.arch}!!!!")
        """)
    c.save_home({"profiles/myprofile": myprofile})
    c.run("profile show ")
    c.save({"conanws.yml": "",
            "pkga/conanfile.py": conanfile})
    c.run("workspace add pkga")
    # The injected -cc is still applied to every "conan install"
    c.run("workspace install -cc core:default_profile=myprofile")
    assert "Generating!: FreeBSD-armv7!!!!" in c.out
    # also the global.conf
    c.save_home({"global.conf": "core:default_profile=myprofile"})
    c.run("workspace install")
    assert "Generating!: FreeBSD-armv7!!!!" in c.out


def test_workspace_defining_only_paths():
    c = TestClient()
    c.run("new workspace")
    conanws_with_labels = textwrap.dedent("""\
    packages:
      - path: liba
      - path: libb
      - path: app1
    """)
    c.save({"conanws.yml": conanws_with_labels})
    # liba with user and channel too
    replace_in_file(ConanFileMock(), os.path.join(c.current_folder, "liba", "conanfile.py"),
                    'version = "0.1"',
                    'version = "0.1"\n    user = "myuser"\n    channel = "mychannel"')
    replace_in_file(ConanFileMock(), os.path.join(c.current_folder, "libb", "conanfile.py"),
                    'self.requires("liba/0.1")',
                    'self.requires("liba/0.1@myuser/mychannel")')
    c.run("workspace info")
    expected = textwrap.dedent("""\
    packages
      - path: liba
      - path: libb
      - path: app1
    """)
    assert expected in c.out
    c.run("workspace install")
    assert "conanfile.py (app1/0.1)" in c.out
    assert "liba/0.1@myuser/mychannel - Editable" in c.out
    assert "libb/0.1 - Editable" in c.out

    c.run("workspace super-install")
    assert "app1/0.1 - Editable" in c.out
    assert "liba/0.1@myuser/mychannel - Editable" in c.out
    assert "libb/0.1 - Editable" in c.out


def test_workspace_defining_duplicate_references():
    """
    Testing duplicate references but different paths
    """
    c = TestClient()
    conanws_with_labels = textwrap.dedent("""\
    packages:
      - path: liba
      - path: liba1
      - path: liba2
    """)
    c.save({
        "conanws.yml": conanws_with_labels,
        "liba/conanfile.py": GenConanfile(name="liba", version="0.1"),
        "liba1/conanfile.py": GenConanfile(name="liba", version="0.1"),
        "liba2/conanfile.py": GenConanfile(name="liba", version="0.1"),
    })
    c.run("workspace install", assert_error=True)
    assert "Workspace package 'liba/0.1' already exists." in c.out


def test_workspace_reference_error():
    c = TestClient()
    conanws_with_labels = textwrap.dedent("""\
    packages:
      - path: libx
    """)
    c.save({"conanws.yml": conanws_with_labels,
            "libx/conanfile.py": ""})
    c.run("workspace install", assert_error=True)
    assert ("Workspace package reference could not be deduced by libx/conanfile.py or it is not"
            " correctly defined in the conanws.yml file") in c.out


def test_workspace_python_error():
    c = TestClient()
    workspace = textwrap.dedent("""\
       from conan import Workspace

       class MyWorkspace(Workspace):
           def packages(self):
               os.listdir(self.folder)
      """)
    c.save({"conanws.yml": "",
            "conanws.py": "bad"})
    c.run("workspace info", assert_error=True)
    assert "ERROR: Error loading conanws.py at" in c.out
    c.save({"conanws.yml": "",
            "conanws.py": workspace})
    c.run("workspace info", assert_error=True)
    assert "ERROR: Workspace conanws.py file: Error in packages() method, line 5" in c.out


class TestPyRequires:
    def test_ws_python_requires(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        pyreq = textwrap.dedent("""\
            from conan import ConanFile

            def mygen(conanfile):
                conanfile.output.info("HELLO!!!")

            class TestPackage(ConanFile):
                name = "pyreq"
                version = "0.1"
                package_type = "python-require"
            """)
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkg"
                version = "0.1"
                python_requires = "pyreq/0.1"
                def generate(self):
                    self.python_requires["pyreq"].module.mygen(self)
            """)
        ws = textwrap.dedent("""\
            packages:
               - path: pyreq
               - path: pkg
               """)
        c.save({"pyreq/conanfile.py": pyreq,
                "pkg/conanfile.py": pkg,
                "conanws.yml": ws})

        c.run("workspace info --format=json")
        ws = json.loads(c.stdout)
        assert ws["packages"] == [{'path': 'pyreq'}, {'path': 'pkg'}]

        c.run("workspace install")
        assert "HELLO!!!" in c.out

    def test_ws_python_requires_extend(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        pyreq = textwrap.dedent("""\
            from conan import ConanFile

            class BaseConan:
                options = {"base": [True, False]}
                default_options = {"base": True}
                def generate(self):
                    self.output.info("HELLO!!!")

            class TestPackage(ConanFile):
                name = "pyreq"
                version = "0.1"
                package_type = "python-require"
            """)
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkg"
                version = "0.1"
                python_requires = "pyreq/0.1"
                python_requires_extend = "pyreq.BaseConan"

                options = {"derived": [True, False]}
                default_options = {"derived": False}

                def init(self):
                    base = self.python_requires["pyreq"].module.BaseConan
                    # Note we pass the base options and default_options
                    self.options.update(base.options, base.default_options)
            """)
        ws = textwrap.dedent("""\
           packages:
              - path: pyreq
              - path: pkg
              """)
        c.save({"pyreq/conanfile.py": pyreq,
                "pkg/conanfile.py": pkg,
                "conanws.yml": ws})

        c.run("workspace info --format=json")
        ws = json.loads(c.stdout)
        assert ws["packages"] == [{'path': 'pyreq'}, {'path': 'pkg'}]

        c.run("workspace install")
        assert "HELLO!!!" in c.out

    def test_ws_python_requires_extend_packages_method(self):
        c = TestClient()

        pyreq = textwrap.dedent("""\
            from conan import ConanFile

            class BaseConan:
                options = {"base": [True, False]}
                default_options = {"base": True}
                def generate(self):
                    self.output.info("HELLO!!!")

            class TestPackage(ConanFile):
                name = "pyreq"
                version = "0.1"
                package_type = "python-require"
            """)
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkg"
                version = "0.1"
                python_requires = "pyreq/0.1"
                python_requires_extend = "pyreq.BaseConan"

                options = {"derived": [True, False]}
                default_options = {"derived": False}

                def init(self):
                    base = self.python_requires["pyreq"].module.BaseConan
                    # Note we pass the base options and default_options
                    self.options.update(base.options, base.default_options)
            """)
        ws = textwrap.dedent("""\
            import os
            from conan import Workspace

            class MyWorkspace(Workspace):
                def packages(self):
                    for f in ("pyreq", "pkg"):
                        conanfile = self.load_conanfile(f)
                        yield {"path": f, "ref": f"{conanfile.name}/{conanfile.version}"}
              """)
        c.save({"pyreq/conanfile.py": pyreq,
                "pkg/conanfile.py": pkg,
                "conanws.py": ws})

        c.run("workspace info --format=json")
        ws = json.loads(c.stdout)
        assert ws["packages"] == [{'path': 'pyreq', 'ref': 'pyreq/0.1'},
                                  {'path': 'pkg', 'ref': 'pkg/0.1'}]

        c.run("workspace install")
        assert "HELLO!!!" in c.out

    def test_ws_python_requires_extend_transitive(self):
        c = TestClient()
        c.save({"conanws.yml": ""})

        pyreqbase = textwrap.dedent("""\
            from conan import ConanFile

            class BaseConan:
                def set_name(self):
                    self.name = "pyreq"
                def set_version(self):
                    self.version = "0.1"

            class TestPackage(ConanFile):
                name = "pyreqbase"
                version = "0.1"
                package_type = "python-require"
            """)

        pyreq = textwrap.dedent("""\
            from conan import ConanFile

            class BaseConan:
                def set_name(self):
                    self.name = "pkg"
                def set_version(self):
                    self.version = "0.2"

            class TestPackage(ConanFile):
                package_type = "python-require"

                python_requires = "pyreqbase/0.1"
                python_requires_extend = "pyreqbase.BaseConan"
            """)
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                python_requires = "pyreq/0.1"
                python_requires_extend = "pyreq.BaseConan"
            """)
        ws = textwrap.dedent("""\
           packages:
              - path: pyreqbase
              - path: pyreq
              - path: pkg
              """)
        # pyreq and pkg inherit name/version from a python_requires base class, which is not
        # resolved during workspace packages() discovery. Use get_ref() to supply the refs.
        ws_py = textwrap.dedent("""\
            from conan import Workspace
            class MyWorkspace(Workspace):
                def get_ref(self, folder):
                    return {"pyreq": "pyreq/0.1", "pkg": "pkg/0.2"}.get(folder)
            """)
        c.save({"pyreqbase/conanfile.py": pyreqbase,
                "pyreq/conanfile.py": pyreq,
                "pkg/conanfile.py": pkg,
                "conanws.yml": ws,
                "conanws.py": ws_py})

        c.run("workspace info --format=json")
        ws = json.loads(c.stdout)
        assert ws["packages"] == [{'path': 'pyreqbase'}, {'path': 'pyreq'}, {'path': 'pkg'}]

        c.run("workspace install")
        assert "conanfile.py (pkg/0.2)" in c.out
        assert "Python requires\n    pyreq/0.1 - Editable\n    pyreqbase/0.1 - Editable" in c.out

    def test_ws_get_ref_hook(self):
        # Users can supply get_ref() when the conanfile doesn't declare name/version
        c = TestClient()
        conanfile = textwrap.dedent("""\
            from conan import ConanFile
            class Lib(ConanFile):
                pass
            """)
        ws_py = textwrap.dedent("""\
            from conan import Workspace
            from conan.api.model import RecipeReference
            class MyWorkspace(Workspace):
                def get_ref(self, folder):
                    if folder == "a":
                        return "pkga/1.0"
                    if folder == "b":
                        return RecipeReference("pkgb", "2.0")
                    return None
            """)
        c.save({"conanws.yml": "packages:\n  - path: a\n  - path: b\n",
                "conanws.py": ws_py,
                "a/conanfile.py": conanfile,
                "b/conanfile.py": conanfile})
        c.run("workspace install")
        assert "pkga/1.0 - Editable" in c.out
        assert "pkgb/2.0 - Editable" in c.out

    def test_ws_init_runs_during_discovery(self):
        # init() is still executed during workspace ref discovery when it doesn't fail
        c = TestClient()
        conanfile = textwrap.dedent("""\
            from conan import ConanFile
            class Lib(ConanFile):
                def init(self):
                    self.name = "pkg"
                    self.version = "0.1"
            """)
        c.save({"conanws.yml": "packages:\n  - path: pkg\n",
                "pkg/conanfile.py": conanfile})
        c.run("workspace install")
        assert "pkg/0.1 - Editable" in c.out

    def test_ws_init_fails_silently_when_needs_pyreqs(self):
        # init() that references self.python_requires (unresolved during discovery) must not
        # abort discovery; set_name/set_version (or static attrs) still supply the ref
        c = TestClient(default_server_user=True)
        c.save({"py/conanfile.py":
                GenConanfile("pyreq", "0.1").with_package_type("python-require")})
        c.run("create py")
        c.run("upload * -r=default -c")
        c.run("remove * -c")
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class Lib(ConanFile):
                name = "pkg"
                version = "0.1"
                python_requires = "pyreq/0.1"
                def init(self):
                    # Would throw during discovery since pyreqs are not resolved
                    _ = self.python_requires["pyreq"].module
            """)
        c.save({"conanws.yml": "packages:\n  - path: pkg\n",
                "pkg/conanfile.py": pkg},
               clean_first=True)
        c.run("workspace install")
        assert "pkg/0.1 - Editable" in c.out

    def test_ws_ref_not_deducible_error(self):
        # When all ref-resolution paths fail, the error must list all alternatives
        c = TestClient()
        conanfile = textwrap.dedent("""\
            from conan import ConanFile
            class Lib(ConanFile):
                pass
            """)
        c.save({"conanws.yml": "packages:\n  - path: pkg\n",
                "pkg/conanfile.py": conanfile})
        c.run("workspace install", assert_error=True)
        assert "Workspace package reference could not be deduced for 'pkg'" in c.out
        assert "'ref: name/version[@user/channel]' in conanws.yml" in c.out
        assert "'name' and 'version' as class attributes in conanfile.py" in c.out
        assert "'set_name()' / 'set_version()' methods in conanfile.py" in c.out
        assert "'get_ref(folder)' method in conanws.py" in c.out

    def test_ws_python_requires_only_in_remote(self):
        # https://github.com/conan-io/conan/issues/20170
        # "workspace create" case: https://github.com/conan-io/conan/issues/20260
        c = TestClient(default_server_user=True)
        pyreq = textwrap.dedent("""\
            from conan import ConanFile

            class BaseConan:
                def source(self):
                    self.output.info("BASE SOURCE!!!")
                def build(self):
                    self.output.info("BASE BUILD!!!")

            class TestPackage(ConanFile):
                name = "pyreq"
                version = "0.1"
                package_type = "python-require"
            """)
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkg"
                version = "0.1"
                python_requires = "pyreq/0.1"
                python_requires_extend = "pyreq.BaseConan"
            """)
        c.save({"py/conanfile.py": pyreq})
        c.run("create py")
        c.run("upload * -r=default -c")
        c.run("remove * -c")
        c.save({"conanws.yml": "packages:\n  - path: pkg\n",
                "pkg/conanfile.py": pkg},
               clean_first=True)
        c.run("workspace source")
        assert "pyreq/0.1: Downloaded" in c.out
        assert "BASE SOURCE!!!" in c.out
        c.run("remove * -c")
        c.run("workspace build")
        assert "pyreq/0.1: Downloaded" in c.out
        assert "BASE BUILD!!!" in c.out
        c.run("remove * -c")
        c.run("workspace install")
        assert "pyreq/0.1: Downloaded" in c.out
        c.run("remove * -c")
        c.run("workspace super-install")
        assert "pyreq/0.1: Downloaded" in c.out
        c.run("remove * -c")
        c.run("workspace create")
        assert "pyreq/0.1: Downloaded" in c.out
        assert "Exported: pkg/0.1" in c.out

    def test_ws_python_requires_editable(self):
        c = TestClient()
        pyreq = textwrap.dedent("""\
            from conan import ConanFile

            class BaseConan:
                def source(self):
                    self.output.info("BASE SOURCE!!!")
                def build(self):
                    self.output.info("BASE BUILD!!!")

            class TestPackage(ConanFile):
                name = "pyreq"
                version = "0.1"
                package_type = "python-require"
            """)
        pkg = textwrap.dedent("""\
            from conan import ConanFile
            class TestPackage(ConanFile):
                name = "pkg"
                version = "0.1"
                python_requires = "pyreq/0.1"
                python_requires_extend = "pyreq.BaseConan"
            """)

        c.save({"py/conanfile.py": pyreq,
                "conanws.yml": "packages:\n  - path: pkg\n",
                "pkg/conanfile.py": pkg})

        c.run("editable add py")

        c.run("workspace source")
        assert "BASE SOURCE!!!" in c.out

        c.run("workspace build")
        assert "BASE BUILD!!!" in c.out

        c.run("workspace install")
        c.assert_listed_require({"pyreq/0.1": "Editable"}, python=True)

        c.run("workspace super-install")
        c.assert_listed_require({"pyreq/0.1": "Editable"}, python=True)

    def test_super_install(self):
        c = TestClient()

        c.save({"conanws.yml": "",
                "dep/conanfile.py": GenConanfile("dep", "0.1").with_package_type("python-require"),
                "liba/conanfile.py": GenConanfile("liba", "0.1").with_python_requires("dep/0.1"),
                "libb/conanfile.py": GenConanfile("libb", "0.1").with_requires("liba/0.1")})

        c.run("workspace add dep")  # This checks it is a python-requires and add it accordingly
        c.run("workspace add liba")
        c.run("workspace add libb")

        c.run("workspace super-install -g CMakeDeps -g CMakeToolchain -of=build")
        assert "Packages build order:\n    liba/0.1: liba\n    libb/0.1: libb" in c.out
        assert "Workspace conanws.py not found in the workspace folder, using default" in c.out
        files = os.listdir(os.path.join(c.current_folder, "build"))
        assert "conan_toolchain.cmake" in files
        assert "dep-config.cmake" not in files

        c.run("workspace complete")
        assert "There are no intermediate packages to add to the workspace" in c.out
        c.run("workspace source")
        assert "Workspace getting sources" in c.out
        c.run("workspace install")
        c.assert_listed_require({"liba/0.1": "Editable"})
        c.assert_listed_require({"dep/0.1": "Editable"}, python=True)
        c.run("workspace create")
        assert "Exported: dep/0.1" in c.out
        assert "Exported: liba/0.1" in c.out
        assert "Exported: libb/0.1" in c.out
        assert "Workspace create liba/0.1" in c.out
        assert "Workspace create libb/0.1" in c.out
        assert "Workspace create dep/0.1" not in c.out


def test_workspace_experimental_warning():
    c = TestClient()
    c.save({"conanws.yml": ""}, clean_first=True)
    c.run("workspace root")
    assert "WARN: experimental: The Workspace feature is experimental" in c.out
    c.run("workspace root -cc core:skip_warnings=\"['experimental']\"")
    assert "WARN: experimental: The Workspace feature is experimental" not in c.out


def test_workspace_install_json_output():
    # https://github.com/conan-io/conan/issues/20591
    c = TestClient()
    c.run("workspace init .")
    # External dependencies: "extbin" has a binary in the cache, "extsrc" only the recipe
    c.save({"extbin/conanfile.py": GenConanfile("extbin", "1.0"),
            "extsrc/conanfile.py": GenConanfile("extsrc", "1.0")})
    c.run("create extbin")
    c.run("export extsrc")
    c.save({"liba/conanfile.py": GenConanfile("liba", "0.1").with_requires("extbin/1.0"),
            "libb/conanfile.py": GenConanfile("libb", "0.1").with_requires("liba/0.1",
                                                                            "extsrc/1.0"),
            "app1/conanfile.py": GenConanfile("app1", "0.1").with_requires("libb/0.1")})
    # Added in a different order than the dependency one
    c.run("workspace add app1")
    c.run("workspace add libb")
    c.run("workspace add liba")
    c.run("workspace install --build=missing --format=json")
    result = json.loads(c.stdout)
    # Same structure as "conan graph build-order", external packages in the first level
    assert set(result) == {"build_order"}
    assert {"order_by", "reduced", "order", "profiles"} == set(result["build_order"])
    order = result["build_order"]["order"]
    assert [[e["ref"].split("#")[0] for e in level] for level in order] == \
           [["extbin/1.0", "extsrc/1.0"], ["liba/0.1"], ["libb/0.1"], ["app1/0.1"]]
    extbin, extsrc = order[0]
    assert extbin["packages"][0][0]["binary"] == "Cache"
    assert extsrc["packages"][0][0]["binary"] == "Build"
    for level in order[1:]:
        assert level[0]["packages"][0][0]["binary"] == "Editable"
