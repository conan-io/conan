import json
import textwrap

import pytest

from conan.test.utils.env import environment_update
from conan.test.utils.tools import TestClient, GenConanfile, TestServer


class TestCompatibleIDsTest:

    def test_compatible_setting_no_binary(self):
        client = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile

           class Pkg(ConanFile):
               settings = "os", "compiler"
               def compatibility(self):
                    if self.settings.compiler == "gcc" and self.settings.compiler.version == "4.9":
                        return [{"settings": [("compiler.version", v)]}
                                for v in ("4.8", "4.7", "4.6")]
               def package_info(self):
                   self.output.info("PackageInfo!: Gcc version: %s!"
                                    % self.settings.compiler.version)
           """)
        profile = textwrap.dedent("""
           [settings]
           os = Linux
           compiler=gcc
           compiler.version=4.9
           compiler.libcxx=libstdc++
           """)
        client.save({"conanfile.py": conanfile,
                     "myprofile": profile})
        # Create package with gcc 4.8
        client.run("export . --name=pkg --version=0.1 --user=user --channel=stable")
        assert ("Exported: "
                "pkg/0.1@user/stable#d165eb4bcdd1c894a97d2a212956f5fe") in client.out
        client.run("export . --name=lib --version=0.1 --user=user --channel=stable")

        # package can be used with a profile gcc 4.9 falling back to 4.8 binary
        client.save({"conanfile.py": GenConanfile().with_requires("pkg/0.1@user/stable",
                                                                  "lib/0.1@user/stable")})
        # No fallback
        client.run("install . -pr=myprofile --build=missing -u=lib")
        assert "pkg/0.1@user/stable: PackageInfo!: Gcc version: 4.9!" in client.out
        client.assert_listed_binary({"pkg/0.1@user/stable":
                                     ("1ded27c9546219fbd04d4440e05b2298f8230047", "Build")})
        assert ("lib/0.1@user/stable: Compatible configurations not found in cache, "
                "checking servers") not in client.out
        assert ("pkg/0.1@user/stable: Compatible configurations not found in cache, "
                "checking servers") in client.out

    def test_compatible_setting_no_user_channel(self):
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Pkg(ConanFile):
                settings = "os", "compiler"
                def compatibility(self):
                    if self.settings.compiler == "gcc" and self.settings.compiler.version == "4.9":
                        return [{"settings": [("compiler.version", v)]}
                                for v in ("4.8", "4.7", "4.6")]
            """)
        profile = textwrap.dedent("""
            [settings]
            os = Linux
            compiler=gcc
            compiler.version=4.9
            compiler.libcxx=libstdc++
            """)
        client.save({"conanfile.py": conanfile,
                     "myprofile": profile})

        # No user/channel
        client.run("create . --name=pkg --version=0.1 -pr=myprofile -s compiler.version=4.8")
        package_id = client.created_package_id("pkg/0.1")

        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1")})
        client.run("install . -pr=myprofile")
        client.assert_listed_binary({"pkg/0.1": (package_id, "Cache")})
        assert "pkg/0.1: Already installed!" in client.out

    def test_compatible_option(self):
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Pkg(ConanFile):
                options = {"optimized": [1, 2, 3]}
                default_options = {"optimized": 1}

                def compatibility(self):
                    return [{"options": [("optimized", v)]}
                            for v in range(int(self.options.optimized), 0, -1)]

                def package_info(self):
                    self.output.info("PackageInfo!: Option optimized %s!"
                                     % self.options.optimized)
            """)
        client.save({"conanfile.py": conanfile})
        client.run("create . --name=pkg --version=0.1 --user=user --channel=stable")
        package_id = client.created_package_id("pkg/0.1@user/stable")
        assert f"Package '{package_id}' created" in client.out

        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1@user/stable")})
        client.run("install . -o pkg/*:optimized=2 -vv")
        # Information messages
        missing_id = "0a8157f8083f5ece34828d27fb2bf5373ba26366"
        assert "pkg/0.1@user/stable: PackageInfo!: Option optimized 1!" in client.out
        assert (f"pkg/0.1@user/stable: Compatible package ID {missing_id} "
                f"equal to the default package ID") in client.out
        assert f"pkg/0.1@user/stable: Main binary package '{missing_id}' missing" in client.out
        assert f"Found compatible package '{package_id}'" in client.out
        # checking the resulting dependencies
        client.assert_listed_binary({"pkg/0.1@user/stable": (package_id, "Cache")})
        assert "pkg/0.1@user/stable: Already installed!" in client.out
        client.run("install . -o pkg/*:optimized=3")
        client.assert_listed_binary({"pkg/0.1@user/stable": (package_id, "Cache")})
        assert "pkg/0.1@user/stable: Already installed!" in client.out

    def test_package_id_consumers(self):
        # If we fallback to a different binary upstream and we are using a "package_revision_mode"
        # the current package should have a different binary package ID too.
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            class Pkg(ConanFile):
                settings = "os", "compiler"
                def compatibility(self):
                    return [{"settings": [("compiler.version", "4.8")]}]
                def package_info(self):
                    self.output.info("PackageInfo!: Gcc version: %s!"
                                     % self.settings.compiler.version)
            """)
        profile = textwrap.dedent("""
            [settings]
            os = Linux
            compiler=gcc
            compiler.version=4.9
            compiler.libcxx=libstdc++
            """)
        client.save_home({"global.conf":
                          "core.package_id:default_unknown_mode=recipe_revision_mode"})
        client.save({"conanfile.py": conanfile,
                     "myprofile": profile})
        # Create package with gcc 4.8
        client.run("create . --name=pkg --version=0.1 --user=user --channel=stable "
                   "-pr=myprofile -s compiler.version=4.8")
        package_id = client.created_package_id("pkg/0.1@user/stable")
        assert f"Package '{package_id}' created" in client.out

        # package can be used with a profile gcc 4.9 falling back to 4.8 binary
        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1@user/stable")})
        client.run("create . --name=consumer --version=0.1 --user=user --channel=stable -pr=myprofile")
        assert "pkg/0.1@user/stable: PackageInfo!: Gcc version: 4.8!" in client.out
        client.assert_listed_binary({"pkg/0.1@user/stable": (package_id, "Cache")})
        assert "pkg/0.1@user/stable: Already installed!" in client.out
        consumer_id = "96465a24a53766aaac28e270d196db295e2fd22a"
        client.assert_listed_binary({"consumer/0.1@user/stable": (consumer_id, "Build")})
        assert f"Package '{consumer_id}' created" in client.out

        # Create package with gcc 4.9
        client.save({"conanfile.py": conanfile})
        client.run("create . --name=pkg --version=0.1 --user=user --channel=stable -pr=myprofile")
        package_id = "1ded27c9546219fbd04d4440e05b2298f8230047"
        assert f"Package '{package_id}' created" in client.out

        # Consume it
        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1@user/stable")})
        client.run("create . --name=consumer --version=0.1 --user=user --channel=stable -pr=myprofile")
        assert "pkg/0.1@user/stable: PackageInfo!: Gcc version: 4.9!" in client.out
        client.assert_listed_binary({"pkg/0.1@user/stable": (f"{package_id}", "Cache")})
        assert "pkg/0.1@user/stable: Already installed!" in client.out
        consumer_id = "41bc915fa380e9a046aacbc21256fcb46ad3179d"
        client.assert_listed_binary({"consumer/0.1@user/stable": (consumer_id, "Build")})
        assert f"Package '{consumer_id}' created" in client.out

    def test_build_missing(self):
        # https://github.com/conan-io/conan/issues/6133
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Conan(ConanFile):
                settings = "os"

                def compatibility(self):
                    if self.settings.os == "Windows":
                        return [{"settings": [("os", "Linux")]}]
                """)

        client.save({"conanfile.py": conanfile})
        client.run("create . --name=pkg --version=0.1 --user=user --channel=testing -s os=Linux")
        package_id = client.created_package_id("pkg/0.1@user/testing")
        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1@user/testing")})
        client.run("install . -s os=Windows --build=missing")
        client.assert_listed_binary({"pkg/0.1@user/testing": (package_id, "Cache")})
        assert "pkg/0.1@user/testing: Already installed!" in client.out

    def test_compatible_package_python_requires(self):
        # https://github.com/conan-io/conan/issues/6609
        client = TestClient()
        client.save({"conanfile.py": GenConanfile()})
        client.run("export . --name=tool --version=0.1")
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Conan(ConanFile):
                settings = "os"
                python_requires = "tool/0.1"

                def compatibility(self):
                    if self.settings.os == "Windows":
                        return [{"settings": [("os", "Linux")]}]
                """)

        client.save({"conanfile.py": conanfile})
        client.run("create . --name=pkg --version=0.1 --user=user --channel=testing -s os=Linux")
        package_id = client.created_package_id("pkg/0.1@user/testing")
        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1@user/testing")})
        client.run("install . -s os=Windows")
        client.assert_listed_binary({"pkg/0.1@user/testing": (package_id, "Cache")})
        assert "pkg/0.1@user/testing: Already installed!" in client.out

    def test_compatible_lockfile(self):
        # https://github.com/conan-io/conan/issues/9002
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            class Pkg(ConanFile):
                settings = "os"
                def compatibility(self):
                    if self.settings.os == "Windows":
                        return [{"settings": [("os", "Linux")]}]
                def package_info(self):
                    self.output.info("PackageInfo!: OS: %s!" % self.settings.os)
            """)

        client.save({"conanfile.py": conanfile})
        client.run("create . --name=pkg --version=0.1 -s os=Linux")
        assert "pkg/0.1: PackageInfo!: OS: Linux!" in client.out
        assert "pkg/0.1: Package '9a4eb3c8701508aa9458b1a73d0633783ecc2270' built" in client.out

        client.save({"conanfile.py": GenConanfile().with_require("pkg/0.1")})
        client.run("lock create . -s os=Windows --lockfile-out=deps.lock")
        client.run("install . -s os=Windows --lockfile=deps.lock")
        assert "pkg/0.1: PackageInfo!: OS: Linux!" in client.out
        assert "9a4eb3c8701508aa9458b1a73d0633783ecc2270" in client.out
        assert "pkg/0.1: Already installed!" in client.out

    def test_compatible_diamond(self):
        # https://github.com/conan-io/conan/issues/9880
        client = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            class Pkg(ConanFile):
                {}
                settings = "build_type"
                def compatibility(self):
                    if self.settings.build_type == "Debug":
                       return [{{"settings": [("build_type", "Release")]}}]
                """)

        private = """def requirements(self):
        self.requires("pkga/0.1", visible=False)
        """
        client.save({"pkga/conanfile.py": conanfile.format(""),
                     "pkgb/conanfile.py": conanfile.format(private),
                     "pkgc/conanfile.py": conanfile.format('requires = "pkga/0.1"'),
                     "pkgd/conanfile.py": conanfile.format('requires = "pkgb/0.1", "pkgc/0.1"')
                     })
        client.run("create pkga --name=pkga --version=0.1 -s build_type=Release")
        client.run("create pkgb --name=pkgb --version=0.1 -s build_type=Release")
        client.run("create pkgc --name=pkgc --version=0.1 -s build_type=Release")

        client.run("install pkgd -s build_type=Debug")
        client.assert_listed_binary({"pkga/0.1":
                                    ("efa83b160a55b033c4ea706ddb980cd708e3ba1b", "Cache")})


    @pytest.mark.parametrize("update", [False, True])
    def test_compatible_reused_by_other_configuration(self, update):
        client = TestClient()
        pkga = textwrap.dedent("""
            from conan import ConanFile
            class Pkg(ConanFile):
                settings = "build_type"
                def compatibility(self):
                    if self.settings.build_type in ("Debug", "RelWithDebInfo"):
                        return [{"settings": [("build_type", "Release")]}]
                """)
        client.save({"pkga/conanfile.py": pkga,
                     "app/conanfile.py": GenConanfile().with_requires("pkga/0.1")
                                                       .with_tool_requires("pkga/0.1")})
        client.run("create pkga --name=pkga --version=0.1 -s build_type=Release "
                   "-s:b build_type=Release")
        u = "-u" if update else ""
        client.run(f"install app -s build_type=Debug -s:b build_type=RelWithDebInfo {u}")
        assert client.out.count("Found compatible package") == 2


class TestNewCompatibility:

    def test_compatible_setting(self):
        c = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Pkg(ConanFile):
                name = "pkg"
                version = "0.1"
                settings = "os", "compiler"

                def compatibility(self):
                    if self.settings.compiler == "gcc" and self.settings.compiler.version == "4.9":
                        return [{"settings": [("compiler.version", v)]}
                                for v in ("4.8", "4.7", "4.6")]

                def package_info(self):
                    self.output.info("PackageInfo!: Gcc version: %s!"
                                     % self.settings.compiler.version)
            """)
        profile = textwrap.dedent("""
            [settings]
            os = Linux
            compiler=gcc
            compiler.version=4.9
            compiler.libcxx=libstdc++
            """)
        c.save({"conanfile.py": conanfile,
                "myprofile": profile})
        # Create package with gcc 4.8
        c.run("create .  -pr=myprofile -s compiler.version=4.8")
        package_id = "c0c95d81351786c6c1103566a27fb1c1f78629ac"
        assert f"Package '{package_id}' created" in c.out

        # package can be used with a profile gcc 4.9 falling back to 4.8 binary
        c.save({"conanfile.py": GenConanfile().with_require("pkg/0.1")})
        c.run("install . -pr=myprofile")
        assert "pkg/0.1: PackageInfo!: Gcc version: 4.8!" in c.out
        c.assert_listed_binary({"pkg/0.1": (f"{package_id}", "Cache")})
        assert "pkg/0.1: Already installed!" in c.out

    def test_compatibility_remove_package_id(self):
        # https://github.com/conan-io/conan/issues/13727
        c = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class PdfiumConan(ConanFile):
                name = "pdfium"
                version = "2020.9"
                settings = "os", "compiler", "arch", "build_type"
                build_policy = "never"

                def compatibility(self):
                    result = []
                    if self.info.settings.build_type == "Debug":
                        result.append({"settings": [("build_type", "Release")]})
                    return result

                def package_id(self):
                    del self.info.settings.compiler.runtime
                    del self.info.settings.compiler.runtime_type
            """)
        profile = textwrap.dedent("""
            [settings]
            os = Windows
            compiler=msvc
            compiler.version=192
            compiler.runtime=dynamic
            build_type=Release
            arch=x86_64
            """)
        c.save({"conanfile.py": conanfile,
                "myprofile": profile})
        c.run("create .  -pr=myprofile", assert_error=True)
        assert "ERROR: This package cannot be created, 'build_policy=never', " \
               "it can only be 'export-pkg'" in c.out
        c.run("export-pkg . -pr=myprofile")
        c.run("list pdfium/2020.9:*")

        c.run("install --requires=pdfium/2020.9 -pr=myprofile -s build_type=Debug")
        assert "Found compatible package" in c.out

    def test_compatibility_erase_package_id(self):
        c = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class PdfiumConan(ConanFile):
                name = "diligent-core"
                version = "1.0"
                settings = "compiler"
                options = {"foo": ["no"]}

                def package_id(self):
                    self.info.settings.compiler.runtime = "foobar"
                    self.info.options.foo = "yes"
            """)
        profile = textwrap.dedent("""
            [settings]
            os = Windows
            compiler=msvc
            compiler.version=192
            compiler.runtime=dynamic
            build_type=Release
            arch=x86_64
            """)
        c.save({"conanfile.py": conanfile,
                "myprofile": profile})

        c.run("create . -pr:a=myprofile -s compiler.cppstd=20")
        c.run("install --requires=diligent-core/1.0 -pr:a=myprofile -s compiler.cppstd=17")
        assert "ERROR: Invalid setting 'foobar' is not a valid 'settings.compiler.runtime' value." not in c.out

    def test_compatibility_msvc_and_cppstd(self):
        """msvc 194 would not find compatible packages built with same version but different cppstd
        due to an issue in the msvc fallback compatibility rule."""
        tc = TestClient()
        profile = textwrap.dedent("""
                   [settings]
                   compiler=msvc
                   compiler.version=194
                   compiler.runtime=dynamic
                   """)
        tc.save({"dep/conanfile.py": GenConanfile("dep", "1.0").with_setting("compiler"),
                 "profile": profile})

        tc.run("create dep -pr=profile -s compiler.cppstd=20")
        tc.run("install --requires=dep/1.0 -pr=profile -s compiler.cppstd=17")
        tc.assert_listed_binary({"dep/1.0": ("b6d26a6bc439b25b434113982791edf9cab4d004", "Cache")})

        tc.run("remove * -c")
        tc.run("create dep -pr=profile -s compiler.version=193 -s compiler.cppstd=20")
        tc.run("install --requires=dep/1.0 -pr=profile -s compiler.cppstd=17")
        assert "compiler.cppstd=20, compiler.version=193" in tc.out
        tc.assert_listed_binary({"dep/1.0": ("535899bb58c3ca7d80a380313d31f4729e735d1c", "Cache")})


class TestCompatibleBuild:
    def test_build_compatible(self):
        c = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile
           from conan.tools.build import check_min_cppstd

           class Pkg(ConanFile):
               name = "pkg"
               version = "0.1"
               settings = "os", "compiler"

               def validate(self):
                   check_min_cppstd(self, 14)
            """)
        c.save({"conanfile.py": conanfile})
        settings = "-s os=Windows -s compiler=gcc -s compiler.version=11 " \
                   "-s compiler.libcxx=libstdc++11 -s compiler.cppstd=11"
        c.run(f"create . {settings}", assert_error=True)
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Invalid: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=compatible:&")
        # the one for cppstd=14 is built!!
        c.assert_listed_binary({"pkg/0.1": ("389803bed06200476fcee1af2023d4e9bfa24ff9", "Build")})
        c.run("list *:*")
        assert "compiler.cppstd: 14" in c.out
        c.run(f"create . {settings} --build=& --build=compatible:&")
        # the one for cppstd=14 is built!!
        c.assert_listed_binary({"pkg/0.1": ("389803bed06200476fcee1af2023d4e9bfa24ff9", "Cache")})

    def test_build_compatible_cant_build(self):
        # requires c++17 to build, can be consumed with c++14
        c = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile
           from conan.tools.build import check_min_cppstd

           class Pkg(ConanFile):
               name = "pkg"
               version = "0.1"
               settings = "os", "compiler"

               def validate(self):
                   check_min_cppstd(self, 14)

               def validate_build(self):
                   check_min_cppstd(self, 17)
            """)
        c.save({"conanfile.py": conanfile})
        settings = "-s os=Windows -s compiler=gcc -s compiler.version=11 " \
                   "-s compiler.libcxx=libstdc++11  -s compiler.cppstd=11"
        c.run(f"create . {settings}", assert_error=True)
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Invalid: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=missing", assert_error=True)
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Invalid: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=compatible:&")
        # the one for cppstd=17 is built!!
        c.assert_listed_binary({"pkg/0.1": ("58fb8ac6c2dc3e3f837253ce1a6ea59011525866", "Build")})
        c.run("list *:*")
        assert "compiler.cppstd: 17" in c.out

    def test_build_compatible_cant_build2(self):
        # requires c++17 to build, can be consumed with c++11
        c = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile
           from conan.tools.build import check_min_cppstd

           class Pkg(ConanFile):
               name = "pkg"
               version = "0.1"
               settings = "os", "compiler"

               def validate(self):
                   check_min_cppstd(self, 11)

               def validate_build(self):
                   check_min_cppstd(self, 17)
            """)
        c.save({"conanfile.py": conanfile})
        settings = "-s os=Windows -s compiler=gcc -s compiler.version=11 " \
                   "-s compiler.libcxx=libstdc++11  -s compiler.cppstd=11"
        c.run(f"create . {settings}", assert_error=True)
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Cannot build for this configuration: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=missing", assert_error=True)
        # the one for cppstd=17 is built!!
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Cannot build for this configuration: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=compatible:&")
        # the one for cppstd=17 is built!!
        c.assert_listed_binary({"pkg/0.1": ("58fb8ac6c2dc3e3f837253ce1a6ea59011525866", "Build")})
        c.run("list *:*")
        assert "compiler.cppstd: 17" in c.out

    def test_build_compatible_cant_build_only(self):
        # requires c++17 to build, but don't specify consumption
        c = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile
           from conan.tools.build import check_min_cppstd

           class Pkg(ConanFile):
               name = "pkg"
               version = "0.1"
               settings = "os", "compiler"

               def validate_build(self):
                   check_min_cppstd(self, 17)
            """)
        c.save({"conanfile.py": conanfile})
        settings = "-s os=Windows -s compiler=gcc -s compiler.version=11 " \
                   "-s compiler.libcxx=libstdc++11  -s compiler.cppstd=11"
        c.run(f"create . {settings}", assert_error=True)
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Cannot build for this configuration: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=missing", assert_error=True)
        # the one for cppstd=17 is built!!
        c.assert_listed_binary({"pkg/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid")})
        assert "pkg/0.1: Cannot build for this configuration: Current cppstd (11)" in c.out

        c.run(f"create . {settings} --build=compatible:&")
        # the one for cppstd=17 is built!!
        c.assert_listed_binary({"pkg/0.1": ("58fb8ac6c2dc3e3f837253ce1a6ea59011525866", "Build")})
        c.run("list *:*")
        assert "compiler.cppstd: 17" in c.out

    def test_multi_level_build_compatible(self):
        c = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile
           from conan.tools.build import check_min_cppstd

           class Pkg(ConanFile):
               name = "{name}"
               version = "0.1"
               settings = "os", "compiler"
               {requires}

               def validate(self):
                   check_min_cppstd(self, {cppstd})
            """)
        c.save({"liba/conanfile.py": conanfile.format(name="liba", cppstd=14, requires=""),
                "libb/conanfile.py": conanfile.format(name="libb", cppstd=17,
                                                      requires='requires="liba/0.1"')})
        c.run("export liba")
        c.run("export libb")
        settings = "-s os=Windows -s compiler=gcc -s compiler.version=11 " \
                   "-s compiler.libcxx=libstdc++11 -s compiler.cppstd=11"
        c.run(f"install --requires=libb/0.1 {settings}", assert_error=True)
        c.assert_listed_binary({"liba/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Invalid"),
                                "libb/0.1": ("144910d65b27bcbf7d544201f5578555bbd0376e", "Invalid")})
        assert "liba/0.1: Invalid: Current cppstd (11)" in c.out
        assert "libb/0.1: Invalid: Current cppstd (11)" in c.out

        c.run(f"install --requires=libb/0.1 {settings} --build=compatible")
        # the one for cppstd=14 is built!!
        c.assert_listed_binary({"liba/0.1": ("389803bed06200476fcee1af2023d4e9bfa24ff9", "Build"),
                                "libb/0.1": ("8f29f49be3ba2b6cbc9fa1e05432ce928b96ae5d", "Build")})
        c.run("list liba:*")
        assert "compiler.cppstd: 14" in c.out
        c.run("list libb:*")
        assert "compiler.cppstd: 17" in c.out

    def test_multi_level_build_compatible_build_order(self):
        c = TestClient()
        conanfile = textwrap.dedent("""
           from conan import ConanFile
           from conan.tools.build import check_min_cppstd

           class Pkg(ConanFile):
               name = "{name}"
               version = "0.1"
               settings = "os", "compiler"
               {requires}

               def validate_build(self):
                   check_min_cppstd(self, {cppstd})
            """)
        c.save({"liba/conanfile.py": conanfile.format(name="liba", cppstd=14, requires=""),
                "libb/conanfile.py": conanfile.format(name="libb", cppstd=17,
                                                      requires='requires="liba/0.1"')})
        c.run("export liba")
        c.run("export libb")
        settings = "-s os=Windows -s compiler=gcc -s compiler.version=11 " \
                   "-s compiler.libcxx=libstdc++11 -s compiler.cppstd=11"
        c.run(f"graph build-order --requires=libb/0.1 {settings} --format=json --order-by=recipe",
              assert_error=True)
        c.assert_listed_binary({"liba/0.1": ("bb33db23c961978d08dc0cdd6bc786b45b3e5943", "Missing"),
                                "libb/0.1": ("144910d65b27bcbf7d544201f5578555bbd0376e", "Missing")})

        c.run(f"graph build-order --requires=libb/0.1 {settings} --build=compatible "
              "--order-by=configuration --format=json", redirect_stdout="build_order.json")
        bo = json.loads(c.load("build_order.json"))
        liba = bo["order"][0][0]
        assert liba["ref"] == "liba/0.1#c1459d256a9c2d3c49d149fd7c43310c"
        assert liba["info"]["compatibility_delta"] == {"settings": [["compiler.cppstd", "14"]]}
        assert liba["build_args"] == "--requires=liba/0.1 --build=compatible:liba/0.1"
        # Lets make sure the build works too
        c.run(f"install {settings} {liba['build_args']}")
        libb = bo["order"][1][0]
        assert libb["ref"] == "libb/0.1#62bb167aaa5306d1ac757bb817797f9e"
        assert libb["info"]["compatibility_delta"] == {"settings": [["compiler.cppstd", "17"]]}
        assert libb["build_args"] == "--requires=libb/0.1 --build=compatible:libb/0.1"
        # Lets make sure the build works too
        c.run(f"install {settings} {libb['build_args']}")

        # Now lets make sure that build-order-merge works too
        c.run(f"graph build-order --requires=libb/0.1 {settings} -s compiler.version=12 "
              "--build=compatible --order-by=configuration --format=json",
              redirect_stdout="build_order2.json")

        c.run(f"graph build-order-merge --file=build_order.json --file=build_order2.json -f=json",
              redirect_stdout="build_order_merged.json")
        bo = json.loads(c.load("build_order_merged.json"))
        for pkg_index in (0, 1):
            liba = bo["order"][0][pkg_index]
            assert liba["ref"] == "liba/0.1#c1459d256a9c2d3c49d149fd7c43310c"
            assert liba["info"]["compatibility_delta"] == {"settings": [["compiler.cppstd", "14"]]}
            assert liba["build_args"] == "--requires=liba/0.1 --build=compatible:liba/0.1"

        # By recipe also works
        c.run("remove *:* -c")
        c.run(f"graph build-order --requires=libb/0.1 {settings} --build=compatible "
              "--order-by=recipe --format=json", redirect_stdout="build_order.json")
        bo = json.loads(c.load("build_order.json"))
        liba = bo["order"][0][0]
        assert liba["ref"] == "liba/0.1#c1459d256a9c2d3c49d149fd7c43310c"
        pkga = liba["packages"][0][0]
        assert pkga["info"]["compatibility_delta"] == {"settings": [["compiler.cppstd", "14"]]}
        assert pkga["build_args"] == "--requires=liba/0.1 --build=compatible:liba/0.1"
        libb = bo["order"][1][0]
        assert libb["ref"] == "libb/0.1#62bb167aaa5306d1ac757bb817797f9e"
        pkgb = libb["packages"][0][0]
        assert pkgb["info"]["compatibility_delta"] == {"settings": [["compiler.cppstd", "17"]]}
        assert pkgb["build_args"] == "--requires=libb/0.1 --build=compatible:libb/0.1"

        # Now lets make sure that build-order-merge works too
        c.run(f"graph build-order --requires=libb/0.1 {settings} -s compiler.version=12 "
              "--order-by=recipe --build=compatible --format=json",
              redirect_stdout="build_order2.json")
        c.run(f"graph build-order-merge --file=build_order.json --file=build_order2.json -f=json",
              redirect_stdout="build_order_merged.json")
        bo = json.loads(c.load("build_order_merged.json"))
        liba = bo["order"][0][0]
        assert liba["ref"] == "liba/0.1#c1459d256a9c2d3c49d149fd7c43310c"
        for pkg_index in (0, 1):
            pkga = liba["packages"][0][pkg_index]
            assert pkga["info"]["compatibility_delta"] == {"settings": [["compiler.cppstd", "14"]]}
            assert pkga["build_args"] == "--requires=liba/0.1 --build=compatible:liba/0.1"

    @pytest.mark.parametrize("validate, validate_build, expected",
                             [("pass", "pass", 14),
                              ("check_min_cppstd(self, 17)", "pass", 17),
                              ("pass", "check_min_cppstd(self, 20)", 20),
                              ("check_min_cppstd(self, 17)", "check_min_cppstd(self, 20)", 20)])
    def test_compatible_build_test_package(self, validate, validate_build, expected):
        """
        This test shows that the --build=compatible does not trigger the build of a dependency
        twice when there is a "test_package"
        """
        tc = TestClient()
        conanfile = textwrap.dedent(f"""
            from conan import ConanFile
            from conan.tools.build import check_min_cppstd

            class Pkg(ConanFile):
                name = "pkg"
                version = "0.1"
                settings = "compiler"

                def validate(self):
                    {validate}

                def validate_build(self):
                    {validate_build}
            """)
        tc.save({"conanfile.py": conanfile,
                 "test_package/conanfile.py": GenConanfile().with_test("pass")})

        tc.run("create . -s os=Linux -s compiler=gcc -s compiler.version=13 "
               "-s compiler.libcxx=libstdc++11 -s compiler.cppstd=14 --build=compatible:&")
        assert f"compiler.cppstd={expected}" in tc.out
        # Without checking if the compatibles are already in the cache, it will build twice,
        # once for the package and once for the test_package
        assert tc.out.count("Building from source pkg/0.1") == 1
        tc.run("list *:*")
        assert f"compiler.cppstd: {expected}" in tc.out

    @pytest.mark.parametrize("validate, validate_build, expected",
                             [("check_min_cppstd(self, 17)", "pass", 17),
                              ("pass", "check_min_cppstd(self, 20)", 20),
                              ("check_min_cppstd(self, 17)", "check_min_cppstd(self, 20)", 20)])
    def test_compatible_consumer_rebuild(self, validate, validate_build, expected):
        """
        This test shows that the --build=compatible does not trigger the build of a dependency
        when it already exists in the cache
        """
        tc = TestClient()
        conanfile = textwrap.dedent(f"""
            from conan import ConanFile
            from conan.tools.build import check_min_cppstd

            class Pkg(ConanFile):
                name = "pkg"
                version = "0.1"
                settings = "compiler"

                def validate(self):
                    {validate}

                def validate_build(self):
                    {validate_build}
            """)
        tc.save({"pkg/conanfile.py": conanfile,
                 "app/conanfile.py": GenConanfile().with_requires("pkg/0.1")})

        settings = ("-s os=Linux -s compiler=gcc -s compiler.version=13 "
                    "-s compiler.libcxx=libstdc++11")
        tc.run(f"create pkg {settings} -s compiler.cppstd=14 --build=compatible:&")
        tc.run("list *:*")
        assert f"compiler.cppstd: {expected}" in tc.out

        if validate == "pass":
            tc.run(f"install app {settings} -s compiler.cppstd=14")
            assert ("pkg/0.1: Found compatible package '151b937d845d306265254e74d7af81d35b2099fc': "
                    "compiler.cppstd=20") in tc.out
        else:
            tc.run(f"install app {settings} -s compiler.cppstd=14", assert_error=True)
            assert "pkg/0.1: Invalid: Current cppstd (14) is lower" in tc.out

        tc.run(f"install app {settings} -s compiler.cppstd=14 --build=compatible")
        assert "pkg/0.1: Found compatible package" in tc.out

        # Without checking if the compatibles are already in the cache, it will build twice,
        # once for the package and once for the test_package
        assert tc.out.count("Building from source pkg/0.1") == 0


def test_compatibility_new_setting_forwards_compat():
    """ This test tries to reflect the following scenario:
    - User adds a new setting (libc.version in this case)
    - This setting is forward compatible
    How is it solved with compatibility.py? Like this:
    """
    tc = TestClient()
    tc.save_home({"settings_user.yml": "libc_version: [1, 2, 3]"})
    tc.save({"conanfile.py": GenConanfile("dep", "1.0").with_settings("libc_version", "compiler")})
    # The extra cppstd and compiler versions are for later demonstrations of combinations of settings
    # The cppstd=17 and compiler.version=193 are used thought until the last 2 install calls
    tc.run("create . -s=libc_version=2 -s=compiler.cppstd=17")
    dep_package_id = tc.created_package_id("dep/1.0")
    tc.run("install --requires=dep/1.0 -s=libc_version=3 -s=compiler.cppstd=17", assert_error=True)
    # We can't compile, because the dep is not compatible
    assert "Missing prebuilt package for 'dep/1.0'" in tc.out

    # Let's create a compatibility extensions
    libc_compat = textwrap.dedent("""
        from conan.tools.scm import Version

        def libc_compat(conanfile):
            # Do we have the setting?
            libc_version = conanfile.settings.get_safe("libc_version")
            if libc_version is None:
                return []
            available_libc_versions = conanfile.settings.libc_version.possible_values()
            ret = []
            for possible_libc_version in available_libc_versions:
                if Version(possible_libc_version) < Version(libc_version):
                    ret.append({"libc_version": possible_libc_version})
            return ret
        """)
    compat = tc.load_home("extensions/plugins/compatibility/compatibility.py")
    compat = "from libc_compat import libc_compat\n" + compat
    compat = compat.replace("# Append more factors for your custom compatibility rules here",
                            "factors.append(libc_compat(conanfile))")
    tc.save_home({"extensions/plugins/compatibility/libc_compat.py": libc_compat,
                  "extensions/plugins/compatibility/compatibility.py": compat})

    # Now we try again, this time app will find the compatible dep with libc_version 2
    tc.run("install --requires=dep/1.0 -s=libc_version=3 -s=compiler.cppstd=17")
    assert f"dep/1.0: Found compatible package '{dep_package_id}'" in tc.out

    # And now we try to create the app with libc_version 1, which is still not compatible
    tc.run("install --requires=dep/1.0 -s=libc_version=1 -s=compiler.cppstd=17", assert_error=True)
    assert "Missing prebuilt package for 'dep/1.0'" in tc.out

    # Now we try again, this time app will find the compatible dep with libc_version 2
    # And see how we're also compatible over a different cppstd
    tc.run("install --requires=dep/1.0 -s=libc_version=3 -s=compiler.cppstd=14")
    assert f"dep/1.0: Found compatible package '{dep_package_id}': compiler.cppstd=17, " \
           f"libc_version=2" in tc.out


class TestListOnlyCompatibilityOptimization:

    @pytest.fixture()
    def client(self):
        tc = TestClient(default_server_user=True)
        compiler_settings = textwrap.dedent("""
                compiler:
                    foo:
                        version: [1]
                        cppstd: [7, 11, 14, 17, 20, 23]""")
        tc.run("version")
        tc.save_home({"settings_user.yml": compiler_settings})
        compat = tc.load_home("extensions/plugins/compatibility/compatibility.py")
        compat = compat.replace("cppstd_possible_values = supported_cppstd(conanfile)",
                                "cppstd_possible_values = [7, 11, 14, 17, 20, 23]")
        tc.save_home({"extensions/plugins/compatibility/compatibility.py": compat})
        return tc

    @pytest.mark.parametrize("update", [True, False])
    def test_remote_compatible_package(self, client, update):
        tc = client
        update_arg = "-u" if update else ""
        compiler_args = "-s compiler=foo -s compiler.version=1"
        tc.save({"conanfile.py": GenConanfile("pkg", "0.1").with_settings("compiler")})
        tc.run(f"create . {compiler_args} -s=compiler.cppstd=14")
        std14_id = tc.created_layout().reference.package_id
        tc.run(f"create . {compiler_args} -s=compiler.cppstd=17")
        std17_id = tc.created_layout().reference.package_id
        tc.run(f"create . {compiler_args} -s=compiler.cppstd=20")
        std20_id = tc.created_layout().reference.package_id

        tc.run(f"upload pkg/0.1:{std20_id} -r=default -c")
        tc.run(f"upload pkg/0.1:{std14_id} -r=default -c")
        tc.run(f"upload pkg/0.1:{std17_id} -r=default -c")

        tc.run("remove * -c")
        tc.run(f"install --requires=pkg/0.1 {compiler_args} -s=compiler.cppstd=11 {update_arg} "
               "-cc core.graph:compatibility_mode=optimized")
        assert f"Found compatible package '{std14_id}'" in tc.out

        tc.run("remove * -c")
        tc.run(f"remove pkg/0.1:{std17_id} -r=default -c")
        tc.run(f"install --requires=pkg/0.1 {compiler_args} -s=compiler.cppstd=17 {update_arg} "
               "-cc core.graph:compatibility_mode=optimized")
        if not update:
            assert "Found 2 compatible configurations in remotes" in tc.out
        assert f"Found compatible package '{std14_id}'" in tc.out

        tc.run(f"create . {compiler_args} -s=compiler.cppstd=11")
        std11_layout = tc.created_layout()
        std11_id = tc.created_layout().reference.package_id
        tc.run(f"upload pkg/0.1:{std11_id} -r=default -c")
        tc.run("remove * -c")
        tc.run(f"install --requires=pkg/0.1 {compiler_args} -s=compiler.cppstd=17 -vvv {update_arg} "
               "-cc core.graph:compatibility_mode=optimized")
        assert f"Found compatible package '{std11_id}'" in tc.out
        # An HTTP request is made to the server to search for compatible packages
        if not update:
            assert "Found 3 compatible configurations in remotes" in tc.out
            assert f"{std11_layout.reference.ref.revision}/search?list_only=True" in tc.out

    def test_remote_compatible_package_update_cache(self, client):
        tc = client
        compiler_args = "-s compiler=foo -s compiler.version=1"
        tc.save({"conanfile.py": GenConanfile("pkg", "0.1")
                    .with_settings("compiler")
                    .with_import("import os, time")
                    .with_import("from conan.tools.files import save")
                    .with_package("save(self, os.path.join(self.package_folder, 'data.txt'), str(time.time()))")
                 })
        tc.run(f"create . {compiler_args} -s=compiler.cppstd=17")
        std17_old_ref = tc.created_layout().reference
        std17_id = std17_old_ref.package_id
        tc.run(f"create . {compiler_args} -s=compiler.cppstd=17")
        std17_new_ref = tc.created_layout().reference
        assert std17_old_ref.revision != std17_new_ref.revision

        tc.run(f"upload pkg/0.1:{std17_id}#latest -r=default -c")
        tc.run(f"remove pkg/0.1:{std17_id}#latest -c")

        tc.run(f"install --requires=pkg/0.1 {compiler_args} -s=compiler.cppstd=11 -r=default -u "
               "-cc core.graph:compatibility_mode=optimized")
        assert "Current package revision is older than the remote one" in tc.out
        assert f"Found compatible package '{std17_id}'" in tc.out
        assert std17_old_ref.revision not in tc.out
        assert std17_new_ref.revision in tc.out

        tc.run("remove * -c")
        tc.run("remove * -r=default -c")

        tc.run(f"create . {compiler_args} -s=compiler.cppstd=20")
        std20_old_ref = tc.created_layout().reference
        std20_id = std20_old_ref.package_id
        tc.run(f"create . {compiler_args} -s=compiler.cppstd=20")
        std20_new_ref = tc.created_layout().reference
        assert std20_old_ref.revision != std20_new_ref.revision

        tc.run(f"upload pkg/0.1:{std20_id}#* -r=default -c")
        tc.run(f"remove pkg/0.1:{std20_id} -c")

        tc.run(f"install --requires=pkg/0.1 {compiler_args} -s=compiler.cppstd=11 -r=default -u "
               "-cc core.graph:compatibility_mode=optimized")
        assert f"Found compatible package '{std20_id}'" in tc.out
        assert std20_old_ref.revision not in tc.out
        assert std20_new_ref.revision in tc.out

    @pytest.mark.parametrize("enable", [True, False])
    @pytest.mark.parametrize("from_remote", [True, False])
    def test_message_if_not_enabled(self, enable, from_remote):
        tc = TestClient(default_server_user=True)
        tc.save({"conanfile.py": GenConanfile("pkg", "0.1").with_settings("compiler")})
        tc.run("create . -s=compiler.cppstd=17")
        if from_remote:
            tc.run("upload * -r=default -c")
            tc.run("remove * -c")
        arg = "-cc core.graph:compatibility_mode=optimized" if enable else ""
        tc.run(f"install --requires=pkg/0.1 -s=compiler.cppstd=14 {arg}")
        if not enable and from_remote:
            assert "A new experimental approach for binary compatibility detection is available" in tc.out
        else:
            assert "A new experimental approach for binary compatibility detection is available" not in tc.out

    @pytest.mark.parametrize("from_remote", [True, False])
    @pytest.mark.parametrize("update", [True, False])
    def test_compatibility_different_settings_per_context(self, from_remote, update):
        tc = TestClient(default_server_user=True)
        tc.save({"protobuf/conanfile.py": GenConanfile("protobuf", "1.0")
                .with_settings("compiler"),
                 "conanfile.py": GenConanfile("consumer", "1.0")
                .with_require("protobuf/1.0")
                .with_tool_requires("protobuf/1.0")
                 })
        tc.run("create protobuf -s=compiler.cppstd=14")
        if from_remote:
            tc.run("upload * -r=default -c")
            tc.run("remove * -c")
        update_arg = "--update" if update else ""
        tc.run(
            f"install . -s=compiler.cppstd=14 -s:b=compiler.cppstd=17 --build=missing {update_arg} "
            "-cc core.graph:compatibility_mode=optimized")

    @pytest.mark.parametrize("update", [True, False])
    def test_compatibility_different_settings_per_context_prevs(self, update):
        tc = TestClient(default_server_user=True)
        proto = GenConanfile("protobuf", "1.0").with_settings("compiler")
        proto.with_package_file("file.txt", env_var="MY_VAR")
        consumer = GenConanfile().with_requires("protobuf/1.0").with_tool_requires("protobuf/1.0")
        tc.save({"protobuf/conanfile.py": proto,
                 "conanfile.py": consumer})

        settings = "-s:a compiler=gcc -s:a compiler.version=9 -s:a compiler.libcxx=libstdc++"
        with environment_update({"MY_VAR": "value"}):
            tc.run(f"create protobuf {settings} -s=compiler.cppstd=14")
        tc.run("upload * -r=default -c")

        tc2 = TestClient(servers=tc.servers)
        tc2.save({"conanfile.py": consumer})
        update_arg = "--update" if update else ""
        tc2.run(f"install . {settings} -s=compiler.cppstd=14 -s:b=compiler.cppstd=17 {update_arg} "
                "-cc core.graph:compatibility_mode=optimized")
        tc2.assert_listed_binary({"protobuf/1.0": ("36d978cbb4dc35906d0fd438732d5e17cd1e388d",
                                                   "Download (default)")})

        with environment_update({"MY_VAR": "value2"}):
            tc.run(f"create protobuf {settings} -s=compiler.cppstd=14")
        tc.run("upload * -r=default -c")
        tc2.run(f"install . {settings} -s=compiler.cppstd=14 -s:b=compiler.cppstd=17 {update_arg} "
                "-cc core.graph:compatibility_mode=optimized")
        origin = "Cache" if not update else "Update (default)"
        tc2.assert_listed_binary({"protobuf/1.0": ("36d978cbb4dc35906d0fd438732d5e17cd1e388d",
                                                   origin)})

    def test_multi_remote(self):
        # https://github.com/conan-io/conan/issues/19342
        c = TestClient(servers={"r1": TestServer(), "r2": TestServer()},
                       inputs=["admin", "password"] * 2)

        c.save({"conanfile.py": GenConanfile("pkg", "0.1").with_settings("compiler")})
        c.run(f"create . -s=compiler.cppstd=14")

        c.run(f"upload * -r=r1 -c")
        c.run(f"upload * -r=r2 -c")
        c.run("remove * -c")
        c.run(f"install --requires=pkg/0.1 -s=compiler.cppstd=17 "
              "-cc core.graph:compatibility_mode=optimized")
        # It doesn't crash
        assert "pkg/0.1: Found 1 compatible configurations in remotes" in c.out


def test_compatibility_remove_cppstd():
    """ This test tries to reflect the following scenario:
    - User recently added compiler.cppstd to their settings
    - But up until now, no package was built with that setting
    - At the user's own risk, we can tell Conan to accept packages built without that setting
    """
    tc = TestClient()
    profile = textwrap.dedent("""
        [settings]
        compiler=gcc
        compiler.version=11
        compiler.libcxx=libstdc++11
        """)
    tc.save({"conanfile.py": GenConanfile("dep", "1.0").with_settings("compiler"),
             "profile": profile})
    tc.run("create . -pr=profile")
    dep_package_id = tc.created_package_id("dep/1.0")
    tc.run("install --requires=dep/1.0 -pr=profile -s=compiler.cppstd=17", assert_error=True)
    # We can't compile, because the dep is not compatible, it's looking for a package with cppstd
    assert "Missing prebuilt package for 'dep/1.0'" in tc.out

    # Let's create a compatibility extensions
    no_cppstd_compat = textwrap.dedent("""
        from conan.tools.scm import Version

        def no_cppstd_compat(conanfile):
            # Do we have the setting?
            cppstd_version = conanfile.settings.get_safe("compiler.cppstd")
            if cppstd_version is None:
                return []
            return [{"compiler.cppstd": None}]
        """)
    compat = tc.load_home("extensions/plugins/compatibility/compatibility.py")
    compat = "from no_cppstd_compat import no_cppstd_compat\n" + compat
    compat = compat.replace("# Append more factors for your custom compatibility rules here",
                            "factors.append(no_cppstd_compat(conanfile))")
    tc.save_home({"extensions/plugins/compatibility/no_cppstd_compat.py": no_cppstd_compat,
                  "extensions/plugins/compatibility/compatibility.py": compat})

    # Now we try again, this time app will find the compatible dep without cppstd
    tc.run("install --requires=dep/1.0 -pr=profile -s=compiler.cppstd=17")
    assert f"dep/1.0: Found compatible package '{dep_package_id}'" in tc.out


class TestCompatibleFlags:

    @pytest.mark.parametrize("components", [True, False])
    def test_compatible_flags(self, components):
        """ The compiler flags depends on the consumer settings, not on the binary compatible
        settings used to create that compatible binary. This test shows how the new info
        can be used to parameterize on the consumer settings
        """
        c = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Pkg(ConanFile):
                settings = "os"

                def compatibility(self):
                    if self.settings.os == "Windows" or self.settings.os == "Macos":
                        return [{"settings": [("os", "Linux")]}]

                def package_info(self):
                    self.cpp_info.cxxflags = ["-mywinflag"]
                    self.cpp_info.cflags = ["-mywinflag"]
                    self.cpp_info.sharedlinkflags = ["-mywinflag"]
                    self.cpp_info.exelinkflags = ["-mywinflag"]
           """)
        plugin = textwrap.dedent("""\
            def flags_map(conanfile, flags, **kwargs):
                result = []
                for d in flags:
                    if d == "-mywinflag":
                        if conanfile.settings.get_safe("os") == "Linux":
                            result.append("-mylinuxflag")
                        elif conanfile.settings.get_safe("os") != "Windows":
                            result.append("-other-os-flag")
                        else:
                            result.append(d)
                    else:
                        result.append(d)
                return result
                """)
        c.save_home({"extensions/plugins/compiler_flags.py": plugin})
        if components:
            conanfile = conanfile.replace(".cpp_info.", ".cpp_info.components['mycomp'].")

        c.save({"pkg/conanfile.py": conanfile,
                "consumer/conanfile.txt": "[requires]\npkg/0.1\n[generators]\nCMakeConfigDeps"})

        c.run("create pkg --name=pkg --version=0.1 -s os=Linux --format=json")
        pkg_json = json.loads(c.stdout)
        expected_serial = ["-mywinflag"]  # The flag at creation time is the original one
        if not components:
            assert pkg_json["graph"]["nodes"]["1"]["cpp_info"]["root"]["cflags"] == expected_serial

        def _check(flag, cmake_file):
            assert f"$<$<COMPILE_LANGUAGE:CXX>:$<$<CONFIG:RELEASE>:{flag}>>" in cmake_file
            assert f"$<$<COMPILE_LANGUAGE:C>:$<$<CONFIG:RELEASE>:{flag}>>" in cmake_file
            assert (f"$<$<STREQUAL:$<TARGET_PROPERTY:TYPE>,SHARED_LIBRARY>:"
                    f"$<$<CONFIG:RELEASE>:{flag}>>") in cmake_file
            assert (f"$<$<STREQUAL:$<TARGET_PROPERTY:TYPE>,EXECUTABLE>:"
                    f"$<$<CONFIG:RELEASE>:{flag}>>") in cmake_file

        c.run("install consumer -s os=Linux")
        cmake = c.load("consumer/pkg-Targets-release.cmake")
        _check("-mylinuxflag", cmake)

        c.run("install consumer -s os=Windows --format=json")
        pkg_json = json.loads(c.stdout)
        if not components:
            assert pkg_json["graph"]["nodes"]["1"]["cpp_info"]["root"]["cflags"] == expected_serial
        cmake = c.load("consumer/pkg-Targets-release.cmake")
        _check("-mywinflag", cmake)

        c.run("install consumer -s os=Macos")
        cmake = c.load("consumer/pkg-Targets-release.cmake")
        _check("-other-os-flag", cmake)

        # Check old CMakeDeps generator
        c.run("install consumer -s os=Linux -s arch=x86_64 -g CMakeDeps")
        cmake = c.load("consumer/pkg-release-x86_64-data.cmake")
        assert "-mylinuxflag" in cmake

    def test_editable(self):
        """ same as above, but more compact condition
        """
        c = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            from conan.tools.microsoft import is_msvc

            class Pkg(ConanFile):
                def layout(self):
                    self.cpp.source.cxxflags = ["-mywineditflag"]

                def package_info(self):
                    self.cpp_info.cxxflags = ["-mywinflag"]
           """)
        consumer = textwrap.dedent("""
            from conan import ConanFile
            class Pkg(ConanFile):
                settings = "compiler"
                requires = "pkg/0.1"
                def generate(self):
                    cpp_info = self.dependencies["pkg"].cpp_info
                    self.output.info(f"CXXFLAGS: {cpp_info.cxxflags}!!!")
                """)
        plugin = textwrap.dedent("""\
            def flags_map(conanfile, flags, **kwargs):
                result = []
                for d in flags:
                    if "mywin" in d:
                        if conanfile.settings.get_safe("compiler") == "msvc":
                            result.append(d)
                    else:
                        result.append(d)
                return result
                """)
        c.save_home({"extensions/plugins/compiler_flags.py": plugin})
        c.save({"pkg/conanfile.py": conanfile,
                "consumer/conanfile.py": consumer})

        settings = "-s compiler=msvc -s compiler.version=193 -s compiler.runtime=dynamic"
        c.run(f"editable add pkg --name=pkg --version=0.1")

        c.run(f"install consumer {settings}")
        assert f"CXXFLAGS: ['-mywineditflag']!!!" in c.out
        c.run(f"install consumer {settings} -s &:compiler=clang -s &:compiler.version=19")
        assert f"CXXFLAGS: []!!!" in c.out

    def test_compatible_flags_direct(self):
        """  same as above but without compatibility
        """
        c = TestClient()
        conanfile = textwrap.dedent("""
            from conan import ConanFile
            from conan.tools.microsoft import is_msvc

            class Pkg(ConanFile):
                settings = "compiler"
                def package_info(self):
                    if is_msvc(self):
                        self.cpp_info.cxxflags = ["/Zc:__cplusplus"]
           """)
        consumer = textwrap.dedent("""
            from conan import ConanFile
            class Pkg(ConanFile):
                settings = "os", "compiler"
                requires = "pkg/0.1"
                def generate(self):
                    cpp_info = self.dependencies["pkg"].cpp_info
                    self.output.info(f"FLAGS: {cpp_info.cxxflags}!!!")
                """)
        plugin = textwrap.dedent("""\
            def flags_map(flags, item, conanfile, **kwargs):
                if item != "cxxflags":
                    return flags
                result = []
                compiler = conanfile.settings.get_safe("compiler")
                for d in flags:
                    if d.startswith("/Zc:"):
                        if compiler == "msvc":
                            result.append(d)
                    else:
                        result.append(d)
                return result
                """)
        c.save_home({"extensions/plugins/compiler_flags.py": plugin})

        c.save({"pkg/conanfile.py": conanfile,
                "consumer/conanfile.py": consumer})

        msvc = ("-s compiler=msvc -s compiler.version=194 -s compiler.runtime=dynamic "
                "-s compiler.cppstd=14")
        clang = ("-s compiler=clang -s compiler.version=19 -s compiler.runtime=dynamic "
                 "-s compiler.cppstd=14 "
                 "-s pkg*:compiler=msvc -s pkg*:compiler.version=194 -s pkg*:compiler.runtime=dynamic "
                 "-s pkg*:compiler.cppstd=14 -s pkg*:compiler.runtime_type=Release")
        c.run(f"create pkg --name=pkg --version=0.1 {msvc}")

        c.run(f"install consumer {msvc}")
        assert "FLAGS: ['/Zc:__cplusplus']!!!" in c.out

        c.run(f"install consumer {clang}")
        assert "FLAGS: []!!!" in c.out


def test_compatible_setting():
    c = TestClient()
    profile = textwrap.dedent("""
        [settings]
        os = Linux
        compiler=gcc
        compiler.version=11
        compiler.libcxx=libstdc++
        """)
    pkg = GenConanfile(version="0.1").with_settings("os", "compiler").with_tool_requires("tool/0.1")
    c.save({"tool/conanfile.py": GenConanfile("tool", "0.1").with_settings("os", "compiler"),
            "pkg/conanfile.py": pkg,
            "profile": profile})

    c.run("export tool")
    c.run("export pkg --name=pkga")
    c.run("export pkg --name=pkgb")
    c.run("export pkg --name=pkgc")

    c.run("install --requires=pkga/0.1 --requires=pkgb/0.1 --requires=pkgc/0.1 "
          "-pr:a=profile -s:a compiler.cppstd=17 --build=pkg*", assert_error=True)
    assert str(c.out).count("tool/0.1: Main binary package "
                            "'e297d0212cdeb8744c601b0e5ea294e62a74582f' missing") == 1
