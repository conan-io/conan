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


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.tool("msys2")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_arm64ec_autotools():
    """ An automake project with a static library, that knows nothing about ARM64EC.
    The flags of AutotoolsToolchain (CFLAGS, LDFLAGS) cannot reach the archiver: AM_PROG_AR
    checks it and then calls it as "ar-lib lib", without any machine type, and lib fails with
    ARM64EC objects unless it gets it from the environment that VCVars defines.
    It requires the ARM64/ARM64EC build tools of Visual Studio
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.gnu import Autotools, AutotoolsToolchain
        class Pkg(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            win_bash = True

            def generate(self):
                tc = AutotoolsToolchain(self)
                env = tc.environment()
                # Not the gcc, ar and ranlib that might be in the msys2 path
                env.define("CC", "cl -nologo")
                env.define("AR", "lib")
                env.define("RANLIB", ":")
                tc.generate(env)

            def build(self):
                self.run("aclocal")
                self.run("autoconf")
                self.run("automake --add-missing --foreign")
                autotools = Autotools(self)
                autotools.configure()
                autotools.make()
                self.run("dumpbin -nologo -headers libhello.a")
                self.run("dumpbin -nologo -headers main.exe")
        """)
    configure_ac = textwrap.dedent("""\
        AC_INIT([hello], [1.0], [some@email.com])
        AM_INIT_AUTOMAKE([-Wall -Werror foreign])
        AC_PROG_CC
        AC_PROG_RANLIB
        AM_PROG_AR
        AC_CONFIG_FILES([Makefile])
        AC_OUTPUT
        """)
    makefile_am = textwrap.dedent("""\
        noinst_LIBRARIES = libhello.a
        libhello_a_SOURCES = hello.c
        bin_PROGRAMS = main
        main_SOURCES = main.c
        main_LDADD = libhello.a
        """)
    not_arm64ec = textwrap.dedent("""\
        #ifndef _M_ARM64EC
        #error "Not compiling for ARM64EC"
        #endif
        """)
    profile = textwrap.dedent("""
        include(default)
        [settings]
        arch=arm64ec
        compiler.version=194
        [conf]
        tools.microsoft.bash:subsystem=msys2
        tools.microsoft.bash:path=bash.exe
        """)
    client.save({"conanfile.py": conanfile,
                 "configure.ac": configure_ac,
                 "Makefile.am": makefile_am,
                 "hello.c": not_arm64ec + "int hello(void) { return 0; }\n",
                 "main.c": not_arm64ec + "int hello(void);\nint main(void) { return hello(); }\n",
                 "profile": profile})
    client.run("build . -pr=profile")
    assert "checking the archiver (lib) interface... lib" in client.out
    lib_headers, exe_headers = str(client.out).split("Dump of file main.exe")
    assert "Dump of file libhello.a" in lib_headers
    # The objects inside the static library are ARM64EC, not ARM64
    assert "machine (ARM64EC)" in lib_headers
    assert "machine (ARM64)" not in lib_headers
    # An ARM64EC image declares the x64 machine type, to be loaded by the x64 processes
    assert "machine (x64)" in exe_headers
    assert "machine (ARM64)" not in exe_headers
