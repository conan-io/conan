import platform
import textwrap

import pytest

from conan.test.utils.tools import TestClient

_arm64ec_hello_c = textwrap.dedent("""\
    #ifndef _M_ARM64EC
    #error "Not compiling for ARM64EC"
    #endif
    int hello(void) { return 0; }
    """)

_arm64ec_main_c = textwrap.dedent("""\
    #ifndef _M_ARM64EC
    #error "Not compiling for ARM64EC"
    #endif
    int hello(void);
    int main(void) { return hello(); }
    """)


def _check_arm64ec_dumpbin(out):
    """ The output of "dumpbin /headers" for hello.lib and then for main.exe """
    lib_headers, exe_headers = str(out).split("Dump of file main.exe")
    assert "Dump of file hello.lib" in lib_headers
    # The objects inside the static library are ARM64EC, not ARM64
    assert "machine (ARM64EC)" in lib_headers
    assert "machine (ARM64)" not in lib_headers
    # An ARM64EC image declares the x64 machine type, to be loaded by the x64 processes
    assert "machine (x64)" in exe_headers
    assert "machine (ARM64)" not in exe_headers


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.tool("cmake", "3.23")
@pytest.mark.tool("ninja")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_arm64ec_cmake_ninja():
    """ CMake has no ARM64EC switch for the Ninja generator: it deduces it from the compiler,
    that reads the environment that VCVars defines, and then CMake adds the machine type to
    the linker and the archiver.
    It requires the ARM64/ARM64EC build tools of Visual Studio
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.cmake import CMake, CMakeToolchain
        class Pkg(ConanFile):
            settings = "os", "compiler", "build_type", "arch"

            def generate(self):
                tc = CMakeToolchain(self, generator="Ninja")
                tc.generate()

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
                self.run("dumpbin /nologo /headers hello.lib")
                self.run("dumpbin /nologo /headers main.exe")
        """)
    cmakelists = textwrap.dedent("""\
        cmake_minimum_required(VERSION 3.15)
        project(hello C)
        message(STATUS "MSVC_C_ARCHITECTURE_ID=${MSVC_C_ARCHITECTURE_ID}")
        add_library(hello STATIC hello.c)
        add_executable(main main.c)
        target_link_libraries(main PRIVATE hello)
        """)
    client.save({"conanfile.py": conanfile,
                 "CMakeLists.txt": cmakelists,
                 "hello.c": _arm64ec_hello_c,
                 "main.c": _arm64ec_main_c})
    client.run("build . -s arch=arm64ec -s compiler.version=194")
    assert "MSVC_C_ARCHITECTURE_ID=ARM64EC" in client.out
    _check_arm64ec_dumpbin(client.out)
