import textwrap

import pytest

from conan.test.utils.tools import TestClient


@pytest.mark.tool("cmake")
@pytest.mark.tool("ninja")
def test_single_config_without_build_type():
    """ A CMake build with a single-config generator (Ninja) and no CMAKE_BUILD_TYPE, which is
    legal in CMake, must be able to find a dependency with CMakeConfigDeps

    Issue: https://github.com/conan-io/conan/issues/20667
    """
    c = TestClient()
    dep = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.files import save

        class Dep(ConanFile):
            name = "dep"
            version = "0.1"
            package_type = "header-library"

            def package(self):
                save(self, os.path.join(self.package_folder, "include", "dep.h"),
                     "#define DEP_VALUE 1")
        """)
    # Not using CMake(conanfile), as its presets would define the CMAKE_BUILD_TYPE.
    # self.run() activates the "conanbuild" environment (vcvars in Windows), needed by Ninja
    consumer = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMakeToolchain

        class Consumer(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            requires = "dep/0.1"
            generators = "CMakeConfigDeps"

            def generate(self):
                CMakeToolchain(self, generator="Ninja").generate()

            def build(self):
                # Empty CMAKE_BUILD_TYPE, as some toolchains (MSVC) default it to Debug otherwise
                self.run("cmake . -G Ninja -DCMAKE_TOOLCHAIN_FILE=conan_toolchain.cmake "
                         "-DCMAKE_BUILD_TYPE=")
                self.run("cmake --build .")
                self.run(os.path.join(".", "app"))
        """)
    cmakelists = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(consumer C)
        find_package(dep CONFIG REQUIRED)
        add_executable(app main.c)
        target_link_libraries(app PRIVATE dep::dep)
        """)
    main = textwrap.dedent("""
        #include "dep.h"
        int main(void) { return DEP_VALUE - 1; }
        """)
    c.save({"dep/conanfile.py": dep,
            "consumer/conanfile.py": consumer,
            "consumer/CMakeLists.txt": cmakelists,
            "consumer/main.c": main})
    c.run("create dep")
    default_profile = c.load_home("profiles/default")
    default_profile = default_profile.replace("build_type=", "# build_type=")
    c.save_home({"profiles/default": default_profile})
    c.run("build consumer")
    assert "Conan: Target declared imported INTERFACE library 'dep::dep'" in c.out
    assert "Please, set the CMAKE_BUILD_TYPE" not in c.out
