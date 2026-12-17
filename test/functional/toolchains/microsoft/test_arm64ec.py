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
                    kits = r"C:\\Program Files (x86)\\Windows Kits\\10"
                    sdk = os.path.join(kits, "Include", "10.0.26100.0")
                    for path in (os.path.join(sdk, "um", "windows.h"),
                                 os.path.join(sdk, "ucrt", "stdlib.h"),
                                 os.path.join(kits, "Lib", "10.0.26100.0", "um", "arm64")):
                        self.output.error(f"DIAG exists {path}: {os.path.exists(path)}")
                    um = os.path.join(sdk, "um")
                    self.output.error(f"DIAG {um}: {os.listdir(um)[:15] if os.path.isdir(um) else None}")
                    for var in ("CMAKE_WINDOWS_KITS_10_DIR", "WindowsSDKVersion", "WindowsSdkDir",
                                "CMAKE_VS_WINDOWS_TARGET_PLATFORM_VERSION", "VSINSTALLDIR"):
                        self.output.error(f"DIAG env {var}={os.environ.get(var)}")
                    self.run("ver", ignore_errors=True)
                    for log in glob.glob("CMakeFiles/CMake*.yaml") + glob.glob("CMakeFiles/CMake*.log"):
                        with open(log, errors="replace") as f:
                            lines = f.read().splitlines()
                        keep = [l for l in lines if any(
                            k in l for k in ("rror", "MSB", "CompilerId", "SDK", "SYSTEM_VERSION",
                                             "msbuild", "MSBuild", "PLATFORM"))]
                        self.output.error(f"DIAG {log}:\\n" + "\\n".join(keep[:80]))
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
    # TODO: Temporary CI probe, remove: explicit SDK for the VS generator, CMake picks 8.1 in CI
    winsdk = "-c tools.microsoft:winsdk_version=10.0.26100.0 " if "Visual" in generator else ""
    client.run(f'build . -s arch=arm64ec -s compiler.version=195 {winsdk}'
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
