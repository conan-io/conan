import textwrap

import pytest

from conan.test.utils.tools import TestClient


class TestConanfileRepeatedGenerators:

    def test_conanfile_txt(self):
        conanfile = textwrap.dedent("""
            [generators]
            CMakeDeps
            CMakeDeps
        """)

        t = TestClient()
        t.save({'conanfile.txt': conanfile})
        t.run("install conanfile.txt")
        assert str(t.out).count("Generator 'CMakeDeps' calling 'generate()'") == 1

    def test_conanfile_py(self):
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Recipe(ConanFile):
                settings = "build_type"
                generators = "CMakeDeps", "CMakeDeps"
        """)
        t = TestClient()
        t.save({'conanfile.py': conanfile})
        t.run("install conanfile.py")
        assert str(t.out).count("Generator 'CMakeDeps' calling 'generate()'") == 1

    def test_python_requires_inheritance(self):
        pyreq = textwrap.dedent("""
            from conan import ConanFile

            class Recipe(ConanFile):
                pass

            class BaseConan(object):
                generators = "CMakeDeps",
        """)
        conanfile = textwrap.dedent("""
            from conan import ConanFile

            class Recipe(ConanFile):
                settings = "build_type"
                python_requires = "base/1.0"
                python_requires_extend = "base.BaseConan"
                settings = "build_type"
                generators = "CMakeDeps",

                def init(self):
                    base = self.python_requires["base"].module.BaseConan
                    self.generators = base.generators + self.generators
        """)

        t = TestClient()
        t.save({'pyreq.py': pyreq, 'conanfile.py': conanfile})
        t.run("export pyreq.py --name=base --version=1.0")
        t.run("install conanfile.py")
        assert str(t.out).count("Generator 'CMakeDeps' calling 'generate()'") == 1

    def test_duplicated_generator_in_member_and_attribue(self):
        """
        Ensure we raise an error when a generator is present both in the generators attribute
        and instanced in the generate() method by the user, which we didn't use to do before 2.0
        """
        conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.cmake import CMakeToolchain

        class Recipe(ConanFile):
            generators = "CMakeToolchain"

            def generate(self):
                tc = CMakeToolchain(self)
                tc.generate()
        """)

        t = TestClient()
        t.save({'conanfile.py': conanfile})
        # This used to not throw any errors
        t.run("install .", assert_error=True)
        assert "was instantiated in the generate() method too" in t.out


@pytest.mark.parametrize("module, generator", [
    ("conan.tools.apple", "XcodeDeps"),
    ("conan.tools.apple", "XcodeToolchain"),
    ("conan.tools.cmake", "CMakeDeps"),
    ("conan.tools.cmake", "CMakeConfigDeps"),
    ("conan.tools.env", "VirtualBuildEnv"),
    ("conan.tools.env", "VirtualRunEnv"),
    ("conan.tools.gnu", "AutotoolsDeps"),
    ("conan.tools.gnu", "AutotoolsToolchain"),
    ("conan.tools.gnu", "GnuToolchain"),
    ("conan.tools.gnu", "MakeDeps"),
    ("conan.tools.gnu", "PkgConfigDeps"),
    ("conan.tools.google", "BazelDeps"),
    ("conan.tools.google", "BazelToolchain"),
    ("conan.tools.meson", "MesonToolchain"),
    ("conan.tools.microsoft", "MSBuildDeps"),
    ("conan.tools.microsoft", "MSBuildToolchain"),
    ("conan.tools.microsoft", "NMakeDeps"),
    ("conan.tools.microsoft", "NMakeToolchain"),
    ("conan.tools.microsoft", "VCVars"),
    ("conan.tools.premake", "PremakeDeps"),
])
def test_duplicated_generator_in_member_and_attribute_all_generators(module, generator):
    conanfile = textwrap.dedent(f"""
        from conan import ConanFile
        from {module} import {generator}

        class Recipe(ConanFile):
            settings = "os", "arch", "compiler", "build_type"
            generators = "{generator}"

            def generate(self):
                {generator}(self).generate()
        """)
    profile = textwrap.dedent("""
        [settings]
        os=Windows
        arch=x86_64
        build_type=Release
        compiler=msvc
        compiler.version=193
        compiler.runtime=dynamic
        compiler.cppstd=17
        """)
    t = TestClient()
    t.save({"conanfile.py": conanfile, "profile": profile})
    t.run("install . -pr:h=profile -pr:b=profile", assert_error=True)
    assert f"{generator} is declared in the generators attribute, but was instantiated in " \
           "the generate() method too" in t.out
