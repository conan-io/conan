import platform
import textwrap

import pytest

from conan.test.utils.tools import TestClient


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
@pytest.mark.tool("visual_studio", "17")
def test_deactivate_vcvars_message():
    client = TestClient()
    conanfile = textwrap.dedent("""
            from conan import ConanFile
            class TestConan(ConanFile):
                generators = "VCVars"
                settings = "os", "compiler", "arch", "build_type"
        """)
    client.save({"conanfile.py": conanfile})
    client.run('install . -s compiler.version=194')
    client.run_command(r'conanbuild.bat')
    assert "[vcvarsall.bat] Environment initialized" in client.out
    client.run_command(r'deactivate_conanvcvars.bat')
    assert "vcvars env cannot be deactivated" in client.out


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows Powershell")
def test_deactivate_vcvars_with_powershell():
    client = TestClient()
    conanfile = textwrap.dedent("""
                from conan import ConanFile
                class TestConan(ConanFile):
                    generators = "VCVars"
                    settings = "os", "compiler", "arch", "build_type"
            """)
    client.save({"conanfile.py": conanfile})
    client.run('install . -c tools.env.virtualenv:powershell=True')
    client.run_command(r'powershell.exe ".\conanbuild.ps1"')
    assert "conanvcvars.ps1: Activated environment" in client.out
    client.run_command(r'powershell.exe ".\deactivate_conanvcvars.ps1"')
    assert "vcvars env cannot be deactivated" in client.out


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_winsdk_version():
    client = TestClient(path_with_spaces=False)
    client.save({"conanfile.txt": "[generators]\nVCVars"})
    client.run('install . -s os=Windows -s compiler=msvc -s compiler.version=193 '
               '-s compiler.cppstd=14 -s compiler.runtime=static '
               '-c tools.microsoft:winsdk_version=10.0')

    vcvars = client.load("conanvcvars.bat")
    assert 'vcvarsall.bat"  amd64 10.0 -vcvars_ver=14.3' in vcvars


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_compiler_update():
    client = TestClient(path_with_spaces=False)
    client.save({"conanfile.txt": "[generators]\nVCVars"})
    client.run('install . -s os=Windows -s compiler=msvc -s compiler.version=193 '
               '-s compiler.cppstd=14 -s compiler.runtime=static '
               '-s compiler.update=3')

    vcvars = client.load("conanvcvars.bat")
    assert 'vcvarsall.bat"  amd64 -vcvars_ver=14.33' in vcvars


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_conf_msvc_update():
    client = TestClient(path_with_spaces=False)
    client.save({"conanfile.txt": "[generators]\nVCVars"})
    client.run('install . -s os=Windows -s compiler=msvc -s compiler.version=193 '
               '-s compiler.cppstd=14 -s compiler.runtime=static '
               '-c tools.microsoft:msvc_update=8.29910')

    vcvars = client.load("conanvcvars.bat")
    assert 'vcvarsall.bat"  amd64 -vcvars_ver=14.38.29910' in vcvars


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_armv8_windows_store():
    client = TestClient(path_with_spaces=False)
    client.save({"conanfile.txt": "[generators]\nVCVars"})
    client.run('install . -s:b os=Windows -s compiler="msvc" -s compiler.version=194 '
               '-s compiler.cppstd=14 -s compiler.runtime=static -s:h arch=armv8 '
               '-s:h os=WindowsStore -s:h os.version=10.0')

    vcvars = client.load("conanvcvars.bat")
    assert 'vcvarsall.bat"  amd64_arm64' in vcvars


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
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
@pytest.mark.parametrize("compiler", ["msvc", "clang"])
def test_vcvars_arm64ec_nmake(compiler):
    """ cl, link and lib are called by the makefile without any ARM64EC argument.
    The VCVars environment defines them.
    It requires the ARM64/ARM64EC build tools of Visual Studio, and for clang, the
    "C++ Clang tools for Windows" component
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        class Pkg(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            generators = "NMakeToolchain"

            def build(self):
                # lib reads _LIB_, llvm-lib needs the wrapper that VCVars adds to the PATH
                lib = "llvm-lib" if self.settings.compiler == "clang" else "lib"
                self.run(f"nmake /nologo /f makefile LIBEXE={lib}")
                self.run("dumpbin /nologo /headers hello.lib")
                self.run("dumpbin /nologo /headers main.exe")
        """)
    makefile = textwrap.dedent("""\
        all: main.exe

        hello.obj: hello.c
        \t$(CC) /c hello.c

        hello.lib: hello.obj
        \t$(LIBEXE) /nologo /out:hello.lib hello.obj

        main.exe: main.c hello.lib
        \t$(CC) main.c hello.lib
        """)
    client.save({"conanfile.py": conanfile,
                 "makefile": makefile,
                 "hello.c": _arm64ec_hello_c,
                 "main.c": _arm64ec_main_c})
    if compiler == "msvc":
        settings = "-s compiler.version=194"
    else:  # The clang-cl inside Visual Studio 17
        settings = ('-s compiler=clang -s compiler.version=19 -s compiler.runtime=dynamic '
                    '-s compiler.runtime_version=v144 '
                    '-c tools.build:compiler_executables="{\'c\': \'clang-cl\', '
                    '\'cpp\': \'clang-cl\'}"')
    client.run(f"build . -s arch=arm64ec {settings}")
    _check_arm64ec_dumpbin(client.out)


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.tool("cmake")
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
