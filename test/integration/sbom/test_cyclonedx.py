import textwrap
import json

import pytest

from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient
from conan.internal.util.files import save
import os

# Using the sbom tool with "conan create"
sbom_hook_post_package = """
import json
import os
from conan.errors import ConanException
from conan.api.output import ConanOutput
from conan.tools.sbom import {cyclone_version}

def post_package(conanfile):
    sbom_{cyclone_version} = {cyclone_version}(conanfile, add_build={add_build}, add_tests={add_tests})
    metadata_folder = conanfile.package_metadata_folder
    file_name = "sbom.cdx.json"
    with open(os.path.join(metadata_folder, file_name), 'w') as f:
        json.dump(sbom_{cyclone_version}, f, indent=4)
    ConanOutput().success(f"CYCLONEDX CREATED - {{conanfile.package_metadata_folder}}")
"""

# Using the sbom tool with "conan install"
sbom_hook_post_generate = """
import json
import os
from conan.errors import ConanException
from conan.api.output import ConanOutput
from conan.tools.sbom import {cyclone_version}

def post_generate(conanfile):
    sbom_{cyclone_version} = {cyclone_version}(conanfile, name={name})
    generators_folder = conanfile.generators_folder
    file_name = "sbom.cdx.json"
    os.mkdir(os.path.join(generators_folder, "sbom"))
    with open(os.path.join(generators_folder, "sbom", file_name), 'w') as f:
        json.dump(sbom_{cyclone_version}, f, indent=4)
    ConanOutput().success(f"CYCLONEDX CREATED - {{conanfile.generators_folder}}")
"""


@pytest.mark.parametrize("cyclone_version", ["cyclonedx_1_4", "cyclonedx_1_6"])
class TestCyclonedx:

    @pytest.fixture()
    def hook_setup_post_package(self, cyclone_version):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_package.format(cyclone_version=cyclone_version,
                                                      add_build=True, add_tests=True))
        return tc

    @pytest.fixture()
    def hook_setup_post_package_no_tool_requires(self, cyclone_version):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_package.format(cyclone_version=cyclone_version,
                                                      add_build=False, add_tests=True))
        return tc

    @pytest.fixture()
    def hook_setup_post_package_no_test(self, cyclone_version):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_package.format(cyclone_version=cyclone_version,
                                                      add_build=True, add_tests=False))
        return tc

    def test_sbom_generation_skipped_dependencies(self, hook_setup_post_package):
        tc = hook_setup_post_package
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "app/conanfile.py": GenConanfile("app", "1.0")
                .with_package_type("application")
                .with_requires("dep/1.0"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_tool_requires("app/1.0")})
        tc.run("create dep")
        tc.run("create app")
        tc.run("create .")
        create_layout = tc.created_layout()

        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = tc.load(cyclone_path)
        # A skipped dependency also shows up in the sbom
        assert "pkg:conan/dep@1.0?rrev=6a99f55e933fb6feeb96df134c33af44" in content

    @pytest.mark.parametrize("lic, n", [('"simple"', 1), ('"multi1", "multi2"', 2),
                                        ('("tuple1", "tuple2")', 2)])
    def test_multi_license(self, hook_setup_post_package, lic, n):
        tc = hook_setup_post_package
        conanfile = textwrap.dedent(f"""
            from conan import ConanFile
            class HelloConan(ConanFile):
                name = 'foo'
                version = '1.0'
                license = {lic}
        """)
        tc.save({"conanfile.py": conanfile})
        tc.run("create .")
        create_layout = tc.created_layout()
        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = json.loads(tc.load(cyclone_path))
        assert len(content["components"][0]["licenses"]) == n

    @pytest.mark.parametrize("lic, keys", [('"Mit"', ["id"]), ('"custom_license name"', ["name"]),
                                           ('("mIT", "custom")', ["id", "name"])])
    def test_license_spdx_valid(self, hook_setup_post_package, lic, keys):
        tc = hook_setup_post_package
        conanfile = textwrap.dedent(f"""
                from conan import ConanFile
                class HelloConan(ConanFile):
                    name = 'foo'
                    version = '1.0'
                    license = {lic}
            """)
        tc.save({"conanfile.py": conanfile})
        tc.run("create .")
        create_layout = tc.created_layout()
        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = json.loads(tc.load(cyclone_path))
        for i, l in enumerate(content["components"][0]["licenses"]):
            assert next(iter(l["license"])) == keys[i]

    def test_sbom_generation_no_tool_requires(self, hook_setup_post_package_no_tool_requires):
        tc = hook_setup_post_package_no_tool_requires
        tc.save({"app/conanfile.py": GenConanfile("app", "1.0")
                .with_package_type("application"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_tool_requires("app/1.0")})
        tc.run("create app")
        tc.run("create .")
        create_layout = tc.created_layout()

        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = tc.load(cyclone_path)

        assert "pkg:conan/app" not in content

    def test_sbom_generation_transitive_test_requires(self, hook_setup_post_package_no_test):
        tc = hook_setup_post_package_no_test
        tc.save({"test_re/conanfile.py": GenConanfile("test_re", "1.0"),
                 "app/conanfile.py": GenConanfile("app", "1.0")
                .with_package_type("application")
                .with_test_requires("test_re/1.0"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_tool_requires("app/1.0")})
        tc.run("create test_re")

        tc.run("create app")
        create_layout = tc.created_layout()
        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = tc.load(cyclone_path)
        assert "pkg:conan/test_re@1.0" not in content

        tc.run("create .")
        create_layout = tc.created_layout()
        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = tc.load(cyclone_path)
        assert "pkg:conan/test_re@1.0" not in content

    def test_sbom_generation_dependency_test_require(self, hook_setup_post_package_no_test):
        tc = hook_setup_post_package_no_test
        tc.save({"special/conanfile.py": GenConanfile("special", "1.0"),
                 "foo/conanfile.py": GenConanfile("foo", "1.0")
                .with_test_requires("special/1.0"),
                 "conanfile.py": GenConanfile("bar", "1.0").with_tool_requires(
                     "foo/1.0").with_require("special/1.0")})
        tc.run("create special")
        tc.run("create foo")

        tc.run("create .")
        create_layout = tc.created_layout()
        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = tc.load(cyclone_path)
        assert "pkg:conan/special@1.0" in content

    @pytest.fixture()
    def hook_setup_post_generate(self, cyclone_version):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_generate.format(cyclone_version=cyclone_version, name=None))
        return tc

    def test_sbom_generation_install_requires(self, hook_setup_post_generate):
        tc = hook_setup_post_generate
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_requires("dep/1.0")})
        tc.run("export dep")
        tc.run("create . --build=missing")

        # cli -> foo -> dep
        tc.run("install --requires=foo/1.0")
        assert os.path.exists(os.path.join(tc.current_folder, "sbom", "sbom.cdx.json"))

    def test_sbom_generation_install_path(self, hook_setup_post_generate):
        tc = hook_setup_post_generate
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_requires("dep/1.0")})
        tc.run("create dep")

        # foo -> dep
        tc.run("install .")
        assert os.path.exists(os.path.join(tc.current_folder, "sbom", "sbom.cdx.json"))

    def test_sbom_generation_install_path_consumer(self, hook_setup_post_generate):
        tc = hook_setup_post_generate
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "conanfile.py": GenConanfile().with_requires("dep/1.0")})
        tc.run("create dep")

        # conanfile.py -> dep
        tc.run("install .")
        assert os.path.exists(os.path.join(tc.current_folder, "sbom", "sbom.cdx.json"))

    def test_sbom_generation_install_path_txt(self, hook_setup_post_generate):
        tc = hook_setup_post_generate
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "conanfile.txt": textwrap.dedent(
                     """
                     [requires]
                     dep/1.0
                     """
                 )})
        tc.run("create dep")

        # foo -> dep
        tc.run("install .")
        assert os.path.exists(os.path.join(tc.current_folder, "sbom", "sbom.cdx.json"))

    def test_sbom_with_special_root_node(self, hook_setup_post_generate):
        # In this test, we have only one node in the subgraph, which has build context, so the number
        # of components after processing it is zero.
        tc = hook_setup_post_generate
        package_name = "foo"

        conanfile = textwrap.dedent("""
                from conan import ConanFile
                class FooPackage(ConanFile):
                    name = "foo"
                    version = "1.0"
                    package_type = "build-scripts"
        """)
        tc.save({"conanfile.py": conanfile})
        tc.run("create .")
        create_layout = tc.created_layout()
        assert os.path.exists(os.path.join(create_layout.build(), "sbom", "sbom.cdx.json"))
        with open(os.path.join(create_layout.build(), "sbom", "sbom.cdx.json"), 'r') as file:
            sbom_json = json.load(file)
            assert package_name in sbom_json["metadata"]["component"]["name"]

    @pytest.mark.parametrize("name, result", [
        ("None", "conan-sbom"),
        ('"custom-name"', "custom-name")
    ])
    def test_sbom_generation_custom_name(self, cyclone_version, name, result):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_generate.format(cyclone_version=cyclone_version, name=name))

        tc.save({"conanfile.py": GenConanfile()})
        tc.run("install .")
        assert os.path.exists(os.path.join(tc.current_folder, "sbom", "sbom.cdx.json"))
        assert f'"name": "{result}"' in tc.load(
            os.path.join(tc.current_folder, "sbom", "sbom.cdx.json"))

    def test_cyclonedx_check_content(self, cyclone_version):
        _sbom_hook_post_package = textwrap.dedent("""
        import json
        import os
        from conan.errors import ConanException
        from conan.api.output import ConanOutput
        from conan.tools.sbom import {cyclone_version}

        def post_package(conanfile):
            sbom_cyclonedx= {cyclone_version}(conanfile)
            metadata_folder = conanfile.package_metadata_folder
            file_name = "sbom.cdx.json"
            with open(os.path.join(metadata_folder, file_name), 'w') as f:
                json.dump(sbom_cyclonedx, f, indent=4)
            ConanOutput().success(f"CYCLONEDX CREATED - {{conanfile.package_metadata_folder}}")
        """)
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, _sbom_hook_post_package.format(cyclone_version=cyclone_version))
        conanfile_bar = textwrap.dedent("""
                from conan import ConanFile
                class HelloConan(ConanFile):
                    name = 'bar'
                    version = '1.0'
                    author = 'conan-dev'
                    package_type = 'application'
            """)

        conanfile_foo = textwrap.dedent("""
            from conan import ConanFile
            class HelloConan(ConanFile):
                name = 'foo'
                version = '1.0'
                author = 'conan-dev'
                package_type = 'application'

                def requirements(self):
                    self.requires("bar/1.0")
        """)
        tc.save({"conanfile.py": conanfile_bar})
        tc.run("create .")
        tc.save({"conanfile.py": conanfile_foo})
        tc.run("create .")

        create_layout = tc.created_layout()
        cyclone_path = os.path.join(create_layout.metadata(), "sbom.cdx.json")
        content = tc.load(cyclone_path)
        content_json = json.loads(content)
        assert "description" not in content_json["components"][0]
        if cyclone_version == 'cyclonedx_1_4':
            assert content_json["metadata"]["component"]["author"] == 'conan-dev'
            assert content_json["metadata"]["component"]["type"] == 'application'
            assert content_json["metadata"]["tools"][0]
            assert content_json["components"][0]["author"] == 'conan-dev'
            assert content_json["components"][0]["type"] == 'application'
        elif cyclone_version == 'cyclonedx_1_6':
            assert not content_json["metadata"]["component"].get("author")
            assert content_json["metadata"]["component"]["authors"][0]["name"] == 'conan-dev'
            assert content_json["metadata"]["component"]["type"] == 'application'
            assert content_json["metadata"]["tools"]["components"][0]
            assert not content_json["components"][0].get("author")
            assert content_json["components"][0]["authors"][0]["name"] == 'conan-dev'
            assert content_json["components"][0]["type"] == 'application'

    def test_sbom_test_requires_skipped(self, cyclone_version):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_generate.format(cyclone_version=cyclone_version, name=None,
                                                       add_build=False, add_tests=False))
        tc.save({"dep/conanfile.py": GenConanfile("mydep", "1.0"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_test_requires("mydep/1.0")})
        tc.run("create dep")
        tc.run("install .")
        content = tc.load("sbom/sbom.cdx.json")
        assert "mydep" not in content

    @pytest.mark.parametrize("install", ["--requires=foo/1.0", ""])
    def test_sbom_deployer(self, cyclone_version, install):
        tc = TestClient()
        tc.save({"dep/conanfile.py": GenConanfile("mydep", "1.0"),
                 "conanfile.py": GenConanfile("foo", "1.0").with_requires("mydep/1.0")})
        tc.run("create dep")
        tc.run("create")
        method = {
            "cyclonedx_1_4": "1.4",
            "cyclonedx_1_6": "1.6",
        }.get(cyclone_version)
        tc.run(f"install {install} --deployer=cyclone_{method}")
        assert os.path.exists(os.path.join(tc.current_folder, f"sbom-cyclonedx-{method}.json"))

    def test_sbom_extra_info(self, cyclone_version):
        hook = textwrap.dedent("""\
            import json
            import os
            from conan.tools.sbom import {cyclone_version}
            from conan.tools.sbom.cyclonedx import _calculate_bomref

            def post_package(conanfile):
                extra_info = {{
                    "bar": {{"description": "by-name", "supplier": {{"name": "Acme"}},
                             "cpe": "cpe:2.3:a:acme:bar:1.0:*:*:*:*:*:*:*"}},
                    "bar/1.0": {{"publisher": "by-name-version"}},
                    "bar/1.0@user/channel": {{"copyright": "by-ref"}},
                    "pkg:conan/bar@1.0": {{"group": "by-purl"}},
                }}
                for node in conanfile.subgraph.nodes:
                    if getattr(node, "name", None) == "bar":
                        extra_info[_calculate_bomref(node)] = {{
                            "properties": [{{"name": "match", "value": "by-bom-ref"}}]
                        }}
                sbom = {cyclone_version}(conanfile, extra_info=extra_info)
                with open(os.path.join(conanfile.package_metadata_folder, "sbom.cdx.json"), "w") as f:
                    json.dump(sbom, f, indent=4)
        """)
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, hook.format(cyclone_version=cyclone_version))
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "conanfile.py": GenConanfile("bar", "1.0").with_requires("dep/1.0")})
        tc.run("create dep")
        tc.run("create . --user=user --channel=channel")
        content = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))
        bar = next(c for c in content["components"] if c["name"] == "bar")
        assert bar["description"] == "by-name"
        assert bar["publisher"] == "by-name-version"
        assert bar["copyright"] == "by-ref"
        assert bar["group"] == "by-purl"
        assert bar["properties"] == [{"name": "match", "value": "by-bom-ref"}]
        assert bar["supplier"] == {"name": "Acme"}
        assert bar["cpe"] == "cpe:2.3:a:acme:bar:1.0:*:*:*:*:*:*:*"

    def test_sbom_annotations_remote(self, cyclone_version):
        tc = TestClient(default_server_user=True)
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, sbom_hook_post_package.format(cyclone_version=cyclone_version,
                                                      add_build=True, add_tests=True))
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "dep/metadata/.conan/annotations.json": json.dumps({"cyclonedx": {
                     "extra_info": {"supplier": {"name": "Acme"}},
                     "dependencies": [{"name": "zlib", "version": "1.2.11"}]}}),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0")})
        tc.run("create dep")
        assert os.path.isfile(os.path.join(tc.exported_layout().metadata(), ".conan",
                                           "annotations.json"))
        tc.run("upload dep/1.0 -r=default -c")
        tc.run("remove * -c")

        tc.run("create app")
        sbom = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))
        assert "zlib" in {c["name"] for c in sbom["components"]}
        dep = next(c for c in sbom["components"] if c["name"] == "dep")
        assert dep["supplier"] == {"name": "Acme"}

    def test_sbom_annotations_deps(self, hook_setup_post_package):
        tc = hook_setup_post_package
        zlib = {"name": "zlib", "version": "1.2.11", "description": "embedded"}
        stb = {"name": "stb", "version": "2.0", "purl": "pkg:github/nothings/stb@2.0",
               "type": "framework"}
        tc.save({"liba/conanfile.py": GenConanfile("liba", "1.0"),
                 "liba/metadata/.conan/annotations.json": json.dumps({"cyclonedx": {"dependencies": [zlib]}}),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("liba/1.0"),
                 "app/metadata/.conan/annotations.json": json.dumps({"cyclonedx": {"dependencies": [zlib, stb]}})})
        tc.run("create liba")
        tc.run("create app")
        sbom = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))

        components = {c["name"]: c for c in sbom["components"]}
        assert [c["name"] for c in sbom["components"]].count("zlib") == 1
        assert components["zlib"]["bom-ref"] == "pkg:generic/zlib@1.2.11"
        assert components["zlib"]["purl"] == "pkg:generic/zlib@1.2.11"
        assert components["zlib"]["type"] == "library"
        assert components["zlib"]["description"] == "embedded"
        assert components["stb"]["bom-ref"] == "pkg:github/nothings/stb@2.0"
        assert components["stb"]["purl"] == "pkg:github/nothings/stb@2.0"
        assert components["stb"]["type"] == "framework"

        dependencies = {d["ref"]: d.get("dependsOn", []) for d in sbom["dependencies"]}
        assert dependencies["pkg:generic/zlib@1.2.11"] == []
        assert dependencies[components["liba"]["bom-ref"]] == ["pkg:generic/zlib@1.2.11"]
        assert set(dependencies[components["app"]["bom-ref"]]) == {
            components["liba"]["bom-ref"], "pkg:generic/zlib@1.2.11", "pkg:github/nothings/stb@2.0"}

    @pytest.mark.parametrize("with_zlib", [True, False])
    def test_sbom_annotations_modified_in_recipe(self, hook_setup_post_package, with_zlib):
        dep = textwrap.dedent("""\
            from conan import ConanFile

            class Dep(ConanFile):
                name = "dep"
                version = "1.0"
                options = {"with_zlib": [True, False]}
                default_options = {"with_zlib": False}

                def configure(self):
                    if self.options.with_zlib:
                        self.annotations["cyclonedx"]["dependencies"].append(
                            {"name": "zlib", "version": "1.2.11"})
            """)
        tc = hook_setup_post_package
        content = {"cyclonedx": {"extra_info": {"supplier": {"name": "Acme"}},
                                 "dependencies": [{"name": "stb", "version": "2.0"}]}}
        tc.save({"dep/conanfile.py": dep,
                 "dep/metadata/.conan/annotations.json": json.dumps(content),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0")})
        tc.run(f"create dep -o &:with_zlib={with_zlib}")
        tc.run(f"create app -o dep/*:with_zlib={with_zlib}")
        sbom = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))
        names = {c["name"] for c in sbom["components"]}
        assert names == {"dep", "app", "stb"} | ({"zlib"} if with_zlib else set())
        dep_component = next(c for c in sbom["components"] if c["name"] == "dep")
        assert dep_component["supplier"] == {"name": "Acme"}

    @staticmethod
    def _annotations_deps(*names):
        return json.dumps({"cyclonedx": {"dependencies": [{"name": n, "version": "1"}
                                                          for n in names]}})

    def _deployer_names(self, tc, cyclone_version, args, folder):
        method = {"cyclonedx_1_4": "1.4", "cyclonedx_1_6": "1.6"}[cyclone_version]
        tc.run(f"install {args} --build=missing --deployer=cyclone_{method} "
               f"--deployer-folder={folder}")
        sbom = json.loads(tc.load(os.path.join(folder, f"sbom-cyclonedx-{method}.json")))
        return {c["name"] for c in sbom["components"]}

    def test_sbom_annotations_install(self, cyclone_version):
        tc = TestClient()
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "dep/metadata/.conan/annotations.json": self._annotations_deps("dep_lib"),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0"),
                 "app/metadata/.conan/annotations.json": self._annotations_deps("app_lib")})
        tc.run("export dep")
        # The local consumer is not exported, its annotations are not loaded
        names = self._deployer_names(tc, cyclone_version, "app", "consumer")
        assert names == {"dep", "dep_lib"}

        # Installed as a requirement, the recipe is a dependency of the graph
        tc.run("export app")
        names = self._deployer_names(tc, cyclone_version, "--requires=app/1.0", "requires")
        assert names == {"app", "app_lib", "dep", "dep_lib"}

    def test_sbom_annotations_editable(self, cyclone_version):
        # Editables are not exported, so the metadata folder is the one next to the recipe
        tc = TestClient()
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "dep/metadata/.conan/annotations.json": self._annotations_deps("dep_lib"),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0")})
        tc.run("editable add dep")
        names = self._deployer_names(tc, cyclone_version, "app", "out")
        assert names == {"dep", "dep_lib"}

    def test_sbom_annotations_workspace(self, cyclone_version):
        tc = TestClient()
        tc.save({"conanws.yml": "",
                 "dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "dep/metadata/.conan/annotations.json": self._annotations_deps("dep_lib"),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0")})
        tc.run("workspace add dep")
        tc.run("workspace add app")
        names = self._deployer_names(tc, cyclone_version, "app", "out")
        assert names == {"dep", "dep_lib"}

    def test_sbom_annotations_platform_requires(self, hook_setup_post_package):
        tc = hook_setup_post_package
        tc.save({"conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0"),
                 "profile": "[platform_requires]\ndep/1.0\n"})
        tc.run("create . -pr=profile")
        sbom = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))
        assert "dep" in {c["name"] for c in sbom["components"]}

    def test_sbom_annotations_reserved_keys(self, hook_setup_post_package):
        tc = hook_setup_post_package
        content = {"cyclonedx": {"dependencies": [{"name": "zlib", "version": "1.2.11"}],
                                 "extra_info": {"supplier": {"name": "Acme"}}, "future": {"x": 1}},
                   "other_tool": {"x": 1}}
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "dep/metadata/.conan/annotations.json": json.dumps(content),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires("dep/1.0")})
        tc.run("create dep")
        tc.run("create app")
        sbom = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))
        assert {c["name"] for c in sbom["components"]} == {"dep", "app", "zlib"}
        dep = next(c for c in sbom["components"] if c["name"] == "dep")
        assert dep["supplier"] == {"name": "Acme"}
        assert "future" not in dep

    def test_metadata_bomref_package_id(self, hook_setup_post_package):
        # The root has name, version and revision, so the metadata bom-ref is built
        # from the conanfile. package_id is read from its graph node.
        tc = hook_setup_post_package
        tc.save({"conanfile.py": GenConanfile("pkg", "1.0")})
        tc.run("create .")
        package_id = tc.created_package_id("pkg/1.0")
        sbom = json.loads(tc.load(os.path.join(tc.created_layout().metadata(), "sbom.cdx.json")))
        metadata_ref = sbom["metadata"]["component"]["bom-ref"]
        assert f"&package_id={package_id}" in metadata_ref
        assert metadata_ref == sbom["components"][0]["bom-ref"]

    def test_visible_false_duplicate_bomref(self, cyclone_version):
        # https://github.com/conan-io/conan/issues/20489
        tc = TestClient()
        tc.save({"liba/conanfile.py": GenConanfile("liba", "1.0"),
                 "libb/conanfile.py": GenConanfile("libb", "1.0")
                .with_requirement("liba/1.0", visible=False),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires(
                     "libb/1.0", "liba/1.0")})
        tc.run("export liba")
        tc.run("export libb")
        method = {"cyclonedx_1_4": "1.4", "cyclonedx_1_6": "1.6"}[cyclone_version]
        tc.run(f"graph info app --deployer=cyclone_{method} --deployer-folder=out")
        sbom = json.loads(tc.load(os.path.join("out", f"sbom-cyclonedx-{method}.json")))
        liba_components = [c["bom-ref"] for c in sbom["components"] if "/liba@" in c["bom-ref"]]
        liba_deps = [d["ref"] for d in sbom["dependencies"] if "/liba@" in d["ref"]]
        assert len(liba_components) == 1
        assert len(liba_deps) == 1

    def test_visible_false_different_packages(self, cyclone_version):
        """
        Same reference with different options gives different package_ids, so each binary
        gets its own bom-ref.
        """
        tc = TestClient()
        tc.save({"dep1/conanfile.py": GenConanfile("dep1", "1.0"),
                 "dep2/conanfile.py": GenConanfile("dep2", "1.0")})
        tc.run("export dep1")
        tc.run("export dep2")

        liba = textwrap.dedent("""
        from conan import ConanFile

        class LibAConan(ConanFile):
            name = "liba"
            version = "1.0"
            options = {"dep": ["dep1", "dep2"]}
            default_options = {"dep": "dep1"}
            def requirements(self):
                if self.options.dep == "dep1":
                    self.requires("dep1/1.0")
                else:
                    self.requires("dep2/1.0")
        """)
        tc.save({"liba/conanfile.py": liba})
        tc.run("export liba")

        tc.save({"libb/conanfile.py": GenConanfile("libb", "1.0").with_requirement(
                     "liba/1.0", visible=False, options={"liba/*:dep": "dep2"}),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires(
                     "libb/1.0", "liba/1.0")})

        tc.run("export libb")
        method = {"cyclonedx_1_4": "1.4", "cyclonedx_1_6": "1.6"}[cyclone_version]
        tc.run(f"graph info app --deployer=cyclone_{method} --deployer-folder=out "
               "-c=tools.graph:skip_binaries=False")
        sbom = json.loads(tc.load(os.path.join("out", f"sbom-cyclonedx-{method}.json")))
        liba_components = [c["bom-ref"] for c in sbom["components"] if "/liba@" in c["bom-ref"]]
        liba_deps = [d["ref"] for d in sbom["dependencies"] if "/liba@" in d["ref"]]
        assert len(set(liba_components)) == len(liba_components) == 2
        assert len(set(liba_deps)) == len(liba_deps) == 2

    def test_visible_false_same_bomref_merges_depends(self, cyclone_version):
        """
        Header-only clears the package_id, so both nodes share one bom-ref even though their
        requirements differ. dependsOn is the union of both.
        """
        tc = TestClient()
        tc.save({"dep1/conanfile.py": GenConanfile("dep1", "1.0"),
                 "dep2/conanfile.py": GenConanfile("dep2", "1.0")})
        tc.run("export dep1")
        tc.run("export dep2")

        liba = textwrap.dedent("""
        from conan import ConanFile

        class LibAConan(ConanFile):
            name = "liba"
            version = "1.0"
            package_type = "header-library"
            implements = ["auto_header_only"]
            options = {"dep": ["dep1", "dep2"]}
            default_options = {"dep": "dep1"}
            def requirements(self):
                if self.options.dep == "dep1":
                    self.requires("dep1/1.0")
                else:
                    self.requires("dep2/1.0")
        """)
        tc.save({"liba/conanfile.py": liba})
        tc.run("export liba")

        tc.save({"libb/conanfile.py": GenConanfile("libb", "1.0").with_requirement(
                     "liba/1.0", visible=False, options={"liba/*:dep": "dep2"}),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires(
                     "libb/1.0", "liba/1.0")})

        tc.run("export libb")
        method = {"cyclonedx_1_4": "1.4", "cyclonedx_1_6": "1.6"}[cyclone_version]
        tc.run(f"graph info app --deployer=cyclone_{method} --deployer-folder=out "
               "-c=tools.graph:skip_binaries=False")
        sbom = json.loads(tc.load(os.path.join("out", f"sbom-cyclonedx-{method}.json")))
        liba_components = [c["bom-ref"] for c in sbom["components"] if "/liba@" in c["bom-ref"]]
        liba_deps = [d for d in sbom["dependencies"] if "/liba@" in d["ref"]]
        assert len(liba_components) == 1
        assert len(liba_deps) == 1
        depends = liba_deps[0]["dependsOn"]
        assert sum("/dep1@" in ref for ref in depends) == 1
        assert sum("/dep2@" in ref for ref in depends) == 1

    def test_visible_false_different_rrevs_both_show(self, cyclone_version):
        """
        Same reference with two recipe revisions. Each revision is a different component.
        """
        tc = TestClient()
        tc.save({"liba/conanfile.py": GenConanfile("liba", "1.0")})
        tc.run("export liba")
        liba_first_rrev = tc.exported_recipe_revision()
        tc.save({"liba/conanfile.py": GenConanfile("liba", "1.0").with_build_msg("new revision")})
        tc.run("export liba")
        liba_second_rrev = tc.exported_recipe_revision()
        tc.save({"libb/conanfile.py": GenConanfile("libb", "1.0").with_requirement(
                     f"liba/1.0#{liba_first_rrev}", visible=False),
                 "app/conanfile.py": GenConanfile("app", "1.0").with_requires(
                     "libb/1.0", f"liba/1.0#{liba_second_rrev}")})
        tc.run("export libb")
        method = {"cyclonedx_1_4": "1.4", "cyclonedx_1_6": "1.6"}[cyclone_version]
        tc.run(f"graph info app --deployer=cyclone_{method} --deployer-folder=out")
        sbom = json.loads(tc.load(os.path.join("out", f"sbom-cyclonedx-{method}.json")))
        liba_components = [c["bom-ref"] for c in sbom["components"] if "/liba@" in c["bom-ref"]]
        liba_deps = [d["ref"] for d in sbom["dependencies"] if "/liba@" in d["ref"]]
        assert len(set(liba_components)) == len(liba_components) == 2
        assert len(set(liba_deps)) == len(liba_deps) == 2


class TestCyclonedx2:
    # Using the sbom tool with "conan create"
    sbom_hook_post_package = textwrap.dedent("""
        import json
        import os
        from conan.errors import ConanException
        from conan.api.output import ConanOutput
        from conan.tools.sbom import cyclonedx_1_4, cyclonedx_1_6

        def post_package(conanfile):
            sbom_cyclonedx_1_4 = cyclonedx_1_4(conanfile, add_build=True, add_tests=True)
            sbom_cyclonedx_1_6 = cyclonedx_1_6(conanfile, add_build=True, add_tests=True)
            with open(os.path.join(conanfile.package_metadata_folder, "sbom14.cdx.json"), 'w') as f:
                json.dump(sbom_cyclonedx_1_4, f, indent=4)
            with open(os.path.join(conanfile.package_metadata_folder, "sbom16.cdx.json"), 'w') as f:
                json.dump(sbom_cyclonedx_1_6, f, indent=4)
        """)

    @pytest.fixture()
    def sbom_hook_client(self):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, self.sbom_hook_post_package)
        return tc

    def test_sbom_generation_create(self, sbom_hook_client):
        tc = sbom_hook_client
        # bar -> engine/1.0 -> matrix/1.0 (same graph as cmake_lib + transitive_libraries, no CMake)
        tc.save({
            "matrix/conanfile.py": GenConanfile("matrix", "1.0"),
            "engine/conanfile.py": GenConanfile("engine", "1.0").with_requires("matrix/1.0"),
            "conanfile.py": GenConanfile("bar", "1.0").with_requires("engine/1.0"),
        })
        tc.run("create matrix")
        tc.run("create engine")
        tc.run("create . -tf=")
        bar_layout = tc.created_layout()
        assert os.path.exists(os.path.join(bar_layout.metadata(), "sbom14.cdx.json"))
        assert os.path.exists(os.path.join(bar_layout.metadata(), "sbom16.cdx.json"))

    @pytest.mark.parametrize("user, channel, user_dep, channel_dep",
                             [("user", None, "user_dep", None),
                              ("user", "channel", "user_dep", "channel_dep")])
    def test_sbom_user_path(self, user, channel, user_dep, channel_dep):
        tc = TestClient()
        hook_path = os.path.join(tc.paths.hooks_path, "hook_sbom.py")
        save(hook_path, self.sbom_hook_post_package)
        channel_ref = f"/{channel_dep}" if channel_dep else ""
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                 "conanfile.py": GenConanfile("main", "1.0").with_requires(
                     f"dep/1.0@{user_dep}{channel_ref}")})
        command = "create dep"
        if user:
            command += f" --user={user_dep}"
        if channel:
            command += f" --channel={channel_dep}"

        tc.run(command)

        command = "create ."
        if user:
            command += f" --user={user}"
        if channel:
            command += f" --channel={channel}"
        tc.run(command)

        for version in ("14", "16"):
            create_layout = tc.created_layout()
            cyclone_path = os.path.join(create_layout.metadata(), f"sbom{version}.cdx.json")
            content = tc.load(cyclone_path)
            content_json = json.loads(content)

            assert content_json["components"][0]["bom-ref"].split("&user=")[
                       1] == f"{user}&channel={channel}" if channel else user
            assert content_json["dependencies"][0]["dependsOn"][0].split("&user=")[
                       1] == f"{user_dep}&channel={channel_dep}" if channel_dep else user_dep
