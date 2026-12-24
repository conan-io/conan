import platform
import textwrap
import os

import pytest

from conan.test.assets.autotools import gen_makefile_am, gen_configure_ac, gen_makefile
from conan.test.assets.genconanfile import GenConanfile
from conan.test.assets.sources import gen_function_cpp
from test.conftest import tools_locations
from test.functional.utils import check_exe_run, check_vs_runtime
from conan.test.utils.tools import TestClient, default_vs_ide_version


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_autotools_bash_complete_ucrt64():
    try:
        msys2_path = tools_locations["msys2"]["system"]["path"]["Windows"]
    except KeyError:  # pragma: no cover
        pytest.skip("msys2 path not defined")  # pragma: no cover

    client = TestClient(path_with_spaces=False)
    profile_win = textwrap.dedent(f"""
        [settings]
        os=Windows
        compiler=gcc
        compiler.version=16
        compiler.libcxx=libstdc++
        compiler.cppstd=17
        arch=x86_64
        build_type=Release

        [conf]
        tools.microsoft.bash:subsystem=msys2-ucrt64
        tools.microsoft.bash:path={msys2_path}/bash.exe
        """)

    main = gen_function_cpp(name="main")
    makefile = gen_makefile(apps=["app"])

    conanfile = textwrap.dedent(r"""
        from conan import ConanFile
        from conan.tools.gnu import Autotools

        class TestConan(ConanFile):
            settings = "os", "compiler", "arch", "build_type"
            generators = "AutotoolsToolchain"

            win_bash = True

            def build(self):
                autotools = Autotools(self)
                autotools.make()
                import os
                path = os.path.abspath(".").replace("\\", "/")
                self.run(f"{path}/app.exe")
        """)

    client.save({"conanfile.py": conanfile,
                 "Makefile": makefile,
                 "app.cpp": main,
                 "profile_win": profile_win})
    client.run("build . -pr=profile_win")
    check_exe_run(client.out, "main", "gcc", "16", "Release", "x86_64", cppstd="17",
                  cxx11_abi=0, subsystem="ucrt64")
    check_vs_runtime("app.exe", client, "15", "Debug", subsystem="ucrt64")


@pytest.mark.slow
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
@pytest.mark.tool("msys2")
@pytest.mark.tool("clang", "20")
# All the pairs of frontend, runtime and build_type values, not all their combinations
@pytest.mark.parametrize("frontend, runtime, build_type", [("clang", "static", "Debug"),
                                                           ("clang", "dynamic", "Release"),
                                                           ("clang-cl", "static", "Release"),
                                                           ("clang-cl", "dynamic", "Debug")])
def test_autotools_bash_complete_clang(frontend, runtime, build_type):
    client = TestClient(path_with_spaces=False)
    # Problem is that msys2 also has clang in the path, so we need to make it explicit
    clangpath = tools_locations["clang"]["20"]["path"]["Windows"]
    # compilers
    c, cpp = ("clang", "clang++") if frontend == "clang" else ("clang-cl", "clang-cl")
    comps = f'{{"cpp":"{cpp}", "c":"{c}", "rc":"{c}"}}'

    toolset_version = {"17": "v144",
                       "18": "v145"}[str(default_vs_ide_version)]

    profile_win = textwrap.dedent(f"""
        [settings]
        os=Windows
        arch=x86_64
        build_type={build_type}
        compiler=clang
        compiler.version=20
        compiler.cppstd=14
        compiler.runtime_version={toolset_version}
        compiler.runtime={runtime}

        [conf]
        tools.build:compiler_executables={comps}
        tools.microsoft.bash:subsystem=msys2
        tools.microsoft.bash:path=bash
        tools.compilation:verbosity=verbose

        [buildenv]
        PATH=+(path){clangpath}
        """)

    main = gen_function_cpp(name="main")
    # The autotools support for "cl" compiler (VS) is very limited, linking with deps doesn't
    # work but building a simple app do
    makefile_am = gen_makefile_am(main="main", main_srcs="main.cpp")
    configure_ac = gen_configure_ac()

    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.gnu import Autotools

        class TestConan(ConanFile):
            settings = "os", "compiler", "arch", "build_type"
            exports_sources = "configure.ac", "Makefile.am", "main.cpp"
            generators = "AutotoolsToolchain"
            win_bash = True

            def build(self):
                # These commands will run in bash activating first the vcvars and
                # then inside the bash activating the
                self.run("aclocal")
                self.run("autoconf")
                self.run("automake --add-missing --foreign")
                autotools = Autotools(self)
                autotools.configure()
                autotools.make()
                autotools.install()
        """)

    client.save({"conanfile.py": conanfile,
                 "configure.ac": configure_ac,
                 "Makefile.am": makefile_am,
                 "main.cpp": main,
                 "profile_win": profile_win})
    client.run("build . -pr=profile_win")
    client.run_command("main.exe")
    assert "__GNUC__" not in client.out
    assert "main __clang_major__20" in client.out
    check_exe_run(client.out, "main", "clang", "20", build_type, "x86_64", None)

    bat_contents = client.load("conanbuild.bat")
    assert "conanvcvars.bat" in bat_contents

    static_runtime = runtime == "static"
    check_vs_runtime("main.exe", client, default_vs_ide_version, build_type=build_type,
                     static_runtime=static_runtime)


@pytest.mark.parametrize("scope", ["build", "run"])
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_add_msys2_path_automatically(scope):
    """ Check that commands like ar, autoconf, etc, that are in the /usr/bin folder together
    with the bash.exe, can be automaticallly used when running in windows bash, without user
    extra addition to [buildenv] of that msys64/usr/bin path

    # https://github.com/conan-io/conan/issues/12110
    """
    client = TestClient(path_with_spaces=False)
    bash_path = None
    try:
        bash_path = tools_locations["msys2"]["system"]["path"]["Windows"] + "/bash.exe"
    except KeyError:  # pragma: no cover
        pytest.skip("msys2 path not defined")  # pragma: no cover

    client.save_home({"global.conf": textwrap.dedent("""
            tools.microsoft.bash:subsystem=msys2
            tools.microsoft.bash:path={}
            """.format(bash_path))})

    conanfile = textwrap.dedent(f"""
        from conan import ConanFile

        class HelloConan(ConanFile):
            name = "hello"
            version = "0.1"

            def configure(self):
                if "{scope}" == "build":
                    self.win_bash = True
                else:
                    self.win_bash_run = True

            def build(self):
                self.run("ar -h", scope="{scope}")
                """)

    client.save({"conanfile.py": conanfile})
    client.run("build .")
    assert "ar.exe" in client.out


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_conf_inherited_in_test_package():
    client = TestClient()
    bash_path = None
    try:
        bash_path = tools_locations["msys2"]["system"]["path"]["Windows"] + "/bash.exe"
    except KeyError:  # pragma: no cover
        pytest.skip("msys2 path not defined")  # pragma: no cover

    conanfile = textwrap.dedent("""
        from conan import ConanFile

        class Recipe(ConanFile):
            name="msys2"
            version="1.0"

            def package_info(self):
                self.conf_info.define("tools.microsoft.bash:subsystem", "msys2")
                self.conf_info.define("tools.microsoft.bash:path", r"{}")
    """.format(bash_path))
    client.save({"conanfile.py": conanfile})
    client.run("create .")

    conanfile = GenConanfile("consumer", "1.0")
    test_package = textwrap.dedent("""
        from conan import ConanFile

        class Recipe(ConanFile):
            name="test"
            version="1.0"
            win_bash = True

            def build_requirements(self):
                self.tool_requires(self.tested_reference_str)
                self.tool_requires("msys2/1.0")

            def build(self):
                self.output.warning(self.conf.get("tools.microsoft.bash:subsystem"))
                self.run("aclocal --version")

            def test(self):
                pass
        """)
    client.save({"conanfile.py": conanfile, "test_package/conanfile.py": test_package})
    client.run("create . -s:b os=Windows -s:h os=Windows")
    assert "are needed to run commands in a Windows subsystem" not in client.out
    assert "aclocal (GNU automake)" in client.out


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
@pytest.mark.tool("msys2")
def test_msys2_and_msbuild():
    """ Check that msbuild can be executed in msys2 environment

    # https://github.com/conan-io/conan/issues/15627
    """
    client = TestClient(path_with_spaces=False)
    profile_win = textwrap.dedent(f"""
        include(default)
        [conf]
        tools.microsoft.bash:subsystem=msys2
        tools.microsoft.bash:path=bash
        """)

    main = gen_function_cpp(name="main")
    # The autotools support for "cl" compiler (VS) is very limited, linking with deps doesn't
    # work but building a simple app do
    makefile_am = gen_makefile_am(main="main", main_srcs="main.cpp")
    configure_ac = gen_configure_ac()

    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.gnu import Autotools
        from conan.tools.microsoft import MSBuild

        class TestConan(ConanFile):
            settings = "os", "compiler", "arch", "build_type"
            exports_sources = "configure.ac", "Makefile.am", "main.cpp", "MyProject.vcxproj"
            generators = "AutotoolsToolchain"
            win_bash = True

            def build(self):
                # These commands will run in bash activating first the vcvars and
                # then inside the bash activating the
                self.run("aclocal")
                self.run("autoconf")
                self.run("automake --add-missing --foreign")
                autotools = Autotools(self)
                autotools.configure()
                autotools.make()
                autotools.install()
                msbuild = MSBuild(self)
                msbuild.build("MyProject.vcxproj")
        """)

    # A minimal project is sufficient - here just copy the application file to another directory
    my_vcxproj = r"""<?xml version="1.0" encoding="utf-8"?>
        <Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
        <ItemGroup Label="ProjectConfigurations">
        <ProjectConfiguration Include="Debug|Win32">
          <Configuration>Debug</Configuration>
          <Platform>Win32</Platform>
        </ProjectConfiguration>
        <ProjectConfiguration Include="Release|Win32">
          <Configuration>Release</Configuration>
          <Platform>Win32</Platform>
        </ProjectConfiguration>
        <ProjectConfiguration Include="Debug|x64">
          <Configuration>Debug</Configuration>
          <Platform>x64</Platform>
        </ProjectConfiguration>
        <ProjectConfiguration Include="Release|x64">
          <Configuration>Release</Configuration>
          <Platform>x64</Platform>
        </ProjectConfiguration>
      </ItemGroup>
      <PropertyGroup Label="Globals">
        <ProjectGuid>{B58316C0-C78A-4E9B-AE8F-5D6368CE3840}</ProjectGuid>
        <Keyword>Win32Proj</Keyword>
      </PropertyGroup>
      <Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props" />
      <PropertyGroup>
        <ConfigurationType>Application</ConfigurationType>
        <PlatformToolset>v141</PlatformToolset>
      </PropertyGroup>
      <Import Project="$(VCTargetsPath)\Microsoft.Cpp.props" />
      <ImportGroup Label="PropertySheets">
        <Import Project="$(UserRootDir)\Microsoft.Cpp.$(Platform).user.props" Condition="exists('$(UserRootDir)\Microsoft.Cpp.$(Platform).user.props')" />
      </ImportGroup>
      <PropertyGroup>
        <OutDir>$(ProjectDir)msbuild_out</OutDir>
      </PropertyGroup>
      <ItemDefinitionGroup>
      </ItemDefinitionGroup>
      <ItemGroup>
        <Content Include="$(ProjectDir)main.exe">
          <CopyToOutputDirectory>PreserveNewest</CopyToOutputDirectory>
        </Content>
      </ItemGroup>
      <Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets" />
    </Project>
    """

    client.save({"conanfile.py": conanfile,
                 "configure.ac": configure_ac,
                 "Makefile.am": makefile_am,
                 "main.cpp": main,
                 "profile_win": profile_win,
                 "MyProject.vcxproj": my_vcxproj})
    client.run("build . -pr=profile_win")
    # Run application in msbuild output directory
    client.run_command(os.path.join("msbuild_out", "main.exe"))
    check_exe_run(client.out, "main", "msvc", None, "Release", "x86_64", None)

    bat_contents = client.load("conanbuild.bat")
    assert "conanvcvars.bat" in bat_contents


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_autotools_support_custom_make():
    """ Check that the conf setting `tools.gnu:make_program` works when set with
    windows native paths. For example, when set programatically by a package
    """
    client = TestClient(path_with_spaces=False)
    bash_path = None
    make_path = None
    try:
        bash_path = tools_locations["msys2"]["system"]["path"]["Windows"] + "/bash.exe"
        make_path = tools_locations["msys2"]["system"]["path"]["Windows"] + "/make.exe"
    except KeyError:  # pragma: no cover
        pytest.skip("msys2 path not defined")  # pragma: no cover
    if not os.path.exists(make_path):
        pytest.skip("msys2 make not installed")  # pragma: no cover

    make_path = make_path.replace("/", "\\")
    assert os.path.exists(make_path)

    profile = textwrap.dedent(f"""
        include(default)

        [conf]
        tools.microsoft.bash:subsystem=msys2
        tools.microsoft.bash:path={bash_path}
        tools.gnu:make_program={make_path}
        tools.build:compiler_executables={{"c": "cl", "cpp": "cl"}}
        """)

    # The autotools support for "cl" compiler (VS) is very limited, linking with deps doesn't
    # work but building a simple app do
    makefile = gen_makefile()

    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.gnu import Autotools

        class TestConan(ConanFile):
            settings = "os", "compiler", "arch", "build_type"
            generators = "AutotoolsToolchain"
            win_bash = True

            def build(self):
                # These commands will run in bash activating first the vcvars and
                # then inside the bash activating the
                autotools = Autotools(self)
                autotools.make()
        """)

    client.save({"conanfile.py": conanfile,
                 "Makefile": makefile,
                 "profile": profile})
    client.run("build . -pr=profile")
    # This used to crash, because ``make_program`` was not unix_path
    assert "Calling build()" in client.out


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.tool("msys2")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_arm64ec_autotools():
    """ An automake project with a static library, that knows nothing about ARM64EC.
    The flags of AutotoolsToolchain (CFLAGS, LDFLAGS) cannot reach the archiver: AM_PROG_AR
    checks it and then calls it as "ar-lib lib", without any machine type, and lib fails with
    ARM64EC objects unless AutotoolsToolchain defines AR as "lib -machine:ARM64EC".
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
                tc.generate()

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
        [buildenv]
        RANLIB=:
        """)
    client.save({"conanfile.py": conanfile,
                 "configure.ac": configure_ac,
                 "Makefile.am": makefile_am,
                 "hello.c": not_arm64ec + "int hello(void) { return 0; }\n",
                 "main.c": not_arm64ec + "int hello(void);\nint main(void) { return hello(); }\n",
                 "profile": profile})
    client.run("build . -pr=profile")
    assert "checking the archiver (lib -machine:ARM64EC) interface... lib" in client.out
    lib_headers, exe_headers = str(client.out).split("Dump of file main.exe")
    assert "Dump of file libhello.a" in lib_headers
    # The objects inside the static library are ARM64EC, not ARM64
    assert "machine (ARM64EC)" in lib_headers
    assert "machine (ARM64)" not in lib_headers
    # An ARM64EC image declares the x64 machine type, to be loaded by the x64 processes
    assert "machine (x64)" in exe_headers
    assert "machine (ARM64)" not in exe_headers


@pytest.mark.tool("visual_studio", "17")
@pytest.mark.tool("msys2")
@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_vcvars_arm64ec_make_shared():
    """ A Makefile that builds a shared library (DLL) and an executable that links with it,
    using only the CC, CFLAGS and LDFLAGS of AutotoolsToolchain, that knows nothing about
    ARM64EC. (libtool cannot be used: its symbol parser doesn't understand the "#name" symbols
    of ARM64EC objects)
    It requires the ARM64/ARM64EC build tools of Visual Studio
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.gnu import Autotools, AutotoolsToolchain
        class Pkg(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            # AutotoolsToolchain defines --enable-shared/--disable-static from this option
            options = {"shared": [True, False]}
            default_options = {"shared": True}
            win_bash = True

            def generate(self):
                tc = AutotoolsToolchain(self)
                tc.generate()

            def build(self):
                autotools = Autotools(self)
                autotools.make()
                self.run("dumpbin -nologo -headers hello.dll")
                self.run("dumpbin -nologo -headers main.exe")
        """)
    makefile = textwrap.dedent("""\
        all: hello.dll main.exe

        hello.dll: hello.c
        \t$(CC) $(CFLAGS) -LD hello.c -Fe:hello.dll $(LDFLAGS)

        main.exe: main.c hello.dll
        \t$(CC) $(CFLAGS) main.c hello.lib -Fe:main.exe $(LDFLAGS)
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
                 "Makefile": makefile,
                 "hello.c": not_arm64ec + "__declspec(dllexport) int hello(void) { return 0; }\n",
                 "main.c": not_arm64ec + "int hello(void);\nint main(void) { return hello(); }\n",
                 "profile": profile})
    client.run("build . -pr=profile")
    dll_headers, exe_headers = str(client.out).split("Dump of file main.exe")
    assert "Dump of file hello.dll" in dll_headers
    # The DLL and the executable of ARM64EC declare the x64 machine type
    assert "machine (x64)" in dll_headers
    assert "machine (ARM64)" not in dll_headers
    assert "machine (x64)" in exe_headers
    assert "machine (ARM64)" not in exe_headers
