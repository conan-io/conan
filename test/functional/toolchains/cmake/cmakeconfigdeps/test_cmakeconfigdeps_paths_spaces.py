import os
import textwrap

import pytest

from conan.test.utils.tools import TestClient


@pytest.mark.tool("cmake")
def test_include_dirs_with_spaces():
    """ An include directory with a space, both inside the package folder and an absolute one
    outside of it (like a system SDK in "C:/Program Files"), must not be split in two
    """
    c = TestClient()
    sdk_include = os.path.join(c.current_folder, "Program Files", "sdk include").replace("\\", "/")
    dep = textwrap.dedent(f"""
        import os
        from conan import ConanFile
        from conan.tools.files import save

        class Dep(ConanFile):
            name = "dep"
            version = "0.1"
            package_type = "header-library"

            def package(self):
                save(self, os.path.join(self.package_folder, "my include", "pkg_header.h"),
                     "#define PKG_VALUE 1")

            def package_info(self):
                self.cpp_info.includedirs = ["my include", "{sdk_include}"]
        """)
    consumer = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.cmake import CMake

        class Consumer(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            requires = "dep/0.1"
            generators = "CMakeConfigDeps", "CMakeToolchain"

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
        """)
    cmakelists = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(consumer C)
        find_package(dep CONFIG REQUIRED)
        add_executable(app main.c)
        target_link_libraries(app PRIVATE dep::dep)
        """)
    main = textwrap.dedent("""
        #include "pkg_header.h"
        #include "sdk_header.h"
        int main(void) { return PKG_VALUE + SDK_VALUE - 2; }
        """)
    c.save({"dep/conanfile.py": dep,
            os.path.join(sdk_include, "sdk_header.h"): "#define SDK_VALUE 1",
            "consumer/conanfile.py": consumer,
            "consumer/CMakeLists.txt": cmakelists,
            "consumer/main.c": main})
    c.run("create dep")
    c.run("build consumer")
    assert "Conan: Target declared imported INTERFACE library 'dep::dep'" in c.out
    targets = c.load("consumer/dep-Targets-release.cmake")
    assert ('"$<$<CONFIG:RELEASE>:${dep_PACKAGE_FOLDER_RELEASE}/my include;'
            f'{sdk_include}>"') in targets
