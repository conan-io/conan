import os
import platform
import re
import textwrap

import pytest

from conan.test.utils.tools import TestClient


@pytest.mark.tool("cmake")
@pytest.mark.skipif(platform.system() == "Windows", reason="Link order matters for GNU ld")
@pytest.mark.parametrize("link", ["multi::multi", "base::base multi::multi"])
def test_component_several_libs_link_order(link):
    """
    The libs of a component that declares several libs must be linked before the requires
    and the system_libs of that component, otherwise static linking fails with GNU ld
    """
    c = TestClient(path_with_spaces=False)
    base = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.files import save

        class Base(ConanFile):
            name = "base"
            version = "0.1"
            settings = "os", "build_type"
            package_type = "static-library"

            def package(self):
                save(self, os.path.join(self.package_folder, "lib", "libbase.a"), "")
                save(self, os.path.join(self.package_folder, "include", "base.h"), "")

            def package_info(self):
                self.cpp_info.libs = ["base"]
        """)
    multi = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.files import save

        class Multi(ConanFile):
            name = "multi"
            version = "0.1"
            settings = "os", "build_type"
            package_type = "static-library"
            requires = "base/0.1"

            def package(self):
                for lib in ("a", "b"):
                    save(self, os.path.join(self.package_folder, "lib", f"lib{lib}.a"), "")
                save(self, os.path.join(self.package_folder, "include", "multi.h"), "")

            def package_info(self):
                self.cpp_info.components["core"].libs = ["a", "b"]
                self.cpp_info.components["core"].requires = ["base::base"]
                self.cpp_info.components["core"].system_libs = ["m"]
        """)
    cmakelists = textwrap.dedent(f"""
        cmake_minimum_required(VERSION 3.15)
        project(app C)
        find_package(multi REQUIRED)
        add_executable(app main.c)
        target_link_libraries(app PRIVATE {link})
        """)
    c.save({"base/conanfile.py": base,
            "multi/conanfile.py": multi,
            "app/CMakeLists.txt": cmakelists,
            "app/main.c": "int main(void) { return 0; }"})
    c.run("create base")
    c.run("create multi")
    c.run("install --requires=multi/0.1 -g CMakeConfigDeps -g CMakeToolchain -of=app")
    c.run_command("cmake -S app -B app/build -G Ninja -DCMAKE_BUILD_TYPE=Release "
                  "-DCMAKE_TOOLCHAIN_FILE=conan_toolchain.cmake")

    ninja = c.load("app/build/build.ninja")
    link_libraries = re.search(r"LINK_LIBRARIES = (.*)", ninja).group(1).split()
    order = [os.path.basename(lib) for lib in link_libraries]
    for lib in ("liba.a", "libb.a"):
        after = order[len(order) - order[::-1].index(lib):]
        assert "libbase.a" in after and "-lm" in after, order
