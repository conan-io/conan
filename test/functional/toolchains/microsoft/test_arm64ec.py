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


@pytest.mark.tool("visual_studio", "18")
@pytest.mark.tool("cmake", "4.4")
@pytest.mark.tool("ninja")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
@pytest.mark.parametrize("generator", ["Ninja", "NMake Makefiles", "Visual Studio 18 2026"])
def test_cmake_arm64ec_generators(generator):
    """ A static C library, a C++ DLL and a C executable, built for arm64ec with every CMake
    generator, and with all linker warnings (LNK4044 for unknown options) as errors.
    The Visual Studio generator handles the ARM64EC platform itself, Ninja and NMake have to
    deduce it from the compiler, that reads the environment that VCVars defines.
    It requires the ARM64/ARM64EC build tools of Visual Studio
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.cmake import CMake, CMakeToolchain
        from conan.tools.microsoft import VCVars
        class Pkg(ConanFile):
            settings = "os", "compiler", "build_type", "arch"

            def generate(self):
                tc = CMakeToolchain(self)
                tc.generate()
                if "Visual" in self.conf.get("tools.cmake.cmaketoolchain:generator"):
                    # Only to have dumpbin, the generator does not need it
                    VCVars(self).generate(scope="run")

            def build(self):
                cmake = CMake(self)
                try:
                    cmake.configure()
                except Exception:
                    # TODO: Temporary CI diagnostics, remove
                    import glob
                    import os
                    sdk_include = r"C:\\Program Files (x86)\\Windows Kits\\10\\Include"
                    sdk_lib = r"C:\\Program Files (x86)\\Windows Kits\\10\\Lib"
                    for folder in (sdk_include, sdk_lib, r"C:\\Program Files (x86)\\Windows Kits"):
                        listing = os.listdir(folder) if os.path.isdir(folder) else "NOT FOUND"
                        self.output.error(f"DIAG {folder}: {listing}")
                    for key in (r"HKLM\\SOFTWARE\\Microsoft\\Windows Kits\\Installed Roots",
                                r"HKLM\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows Kits\\Installed Roots"):
                        self.run(f'reg query "{key}"', ignore_errors=True)
                    logs = glob.glob("CMakeFiles/CMake*.log") + glob.glob("CMakeFiles/CMake*.yaml")
                    for log in logs:
                        with open(log, errors="replace") as f:
                            self.output.error(f"DIAG {log}:\\n{f.read()[-8000:]}")
                    raise
                cmake.build()
                visual = "Visual" in self.conf.get("tools.cmake.cmaketoolchain:generator")
                folder = "Release/" if visual else ""
                env = "conanrun" if visual else "conanbuild"
                for binary in ("hello.lib", "world.dll", "main.exe"):
                    self.run(f"dumpbin /nologo /headers {folder}{binary}", env=env)
        """)
    cmakelists = textwrap.dedent("""\
        cmake_minimum_required(VERSION 3.15)
        project(hello C CXX)
        set(CMAKE_STATIC_LINKER_FLAGS "${CMAKE_STATIC_LINKER_FLAGS} /WX")
        message(STATUS "MSVC_C_ARCHITECTURE_ID=${MSVC_C_ARCHITECTURE_ID}")
        add_library(hello STATIC hello.c)
        add_library(world SHARED world.cpp)
        add_executable(main main.c)
        target_link_libraries(main PRIVATE hello world)
        """)
    hello_c = textwrap.dedent("""\
        #ifndef _M_ARM64EC
        #error "Not compiling for ARM64EC"
        #endif
        int hello(void) { return 0; }
        """)
    world_cpp = textwrap.dedent("""\
        #ifndef _M_ARM64EC
        #error "Not compiling for ARM64EC"
        #endif
        extern "C" __declspec(dllexport) int world(void) { return 0; }
        """)
    main_c = textwrap.dedent("""\
        #ifndef _M_ARM64EC
        #error "Not compiling for ARM64EC"
        #endif
        int hello(void);
        int world(void);
        int main(void) { return hello() + world(); }
        """)
    client.save({"conanfile.py": conanfile,
                 "CMakeLists.txt": cmakelists,
                 "hello.c": hello_c,
                 "world.cpp": world_cpp,
                 "main.c": main_c})
    client.run(f'build . -s arch=arm64ec -s compiler.version=195 '
               f'-c tools.cmake.cmaketoolchain:generator="{generator}" '
               f'-c tools.build:sharedlinkflags="[\'/WX\']" '
               f'-c tools.build:exelinkflags="[\'/WX\']"')
    assert "LNK4044" not in client.out
    assert "MSVC_C_ARCHITECTURE_ID=ARM64EC" in client.out
    lib, dll, exe = str(client.out).split("Dump of file ")[-3:]
    assert "hello.lib" in lib.splitlines()[0]
    assert "world.dll" in dll.splitlines()[0]
    assert "main.exe" in exe.splitlines()[0]
    # The objects inside the static library are ARM64EC, not ARM64
    assert "machine (ARM64EC)" in lib
    assert "machine (ARM64)" not in lib
    # An ARM64EC image declares the x64 machine type, to be loaded by the x64 processes
    for headers in (dll, exe):
        assert "machine (x64)" in headers
        assert "machine (ARM64)" not in headers
