import os
import platform
import textwrap

import pytest

from conan.test.assets.cmake import gen_cmakelists
from conan.test.assets.sources import gen_function_cpp
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.mocks import ConanFileMock
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import TestClient
from conan.tools.env.environment import environment_wrap_command


@pytest.fixture
def client():
    # We use special characters and spaces, to check everything works
    # https://github.com/conan-io/conan/issues/12648
    # FIXME: This path still fails the creation of the deactivation script
    cache_folder = os.path.join(temp_folder(), "[sub] folder")
    client = TestClient(cache_folder)
    conanfile = str(GenConanfile("pkg", "0.1"))
    conanfile += """

    def package_info(self):
        self.buildenv_info.define_path("MYPATH1", "c:/path/to/ar")
        self.runenv_info.define("MYVAR1", 'some nice content\" with quotes')
    """
    client.save({"conanfile.py": conanfile})
    client.run("create .")
    client.save_home({"global.conf": "tools.env.virtualenv:powershell=powershell.exe\n"})
    return client


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows powershell")
def test_virtualenv(client):
    conanfile = textwrap.dedent("""
        import os
        from conan import ConanFile

        class ConanFileToolsTest(ConanFile):
            name = "app"
            version = "0.1"
            requires = "pkg/0.1"

            def build(self):
                self.output.info("----------BUILD----------------")
                self.run("set")
                self.output.info("----------RUN----------------")
                self.run("set", env="conanrun")
        """)
    client.save({"conanfile.py": conanfile})
    client.run("install . -s:b os=Windows -s:h os=Windows")

    with open(os.path.join(client.current_folder, "conanbuildenv.ps1"), "r", encoding="utf-16") as f:
        buildenv = f.read()
    assert '$env:MYPATH1="c:/path/to/ar"' in buildenv
    build = client.load("conanbuild.ps1")
    assert "conanbuildenv.ps1" in build

    with open(os.path.join(client.current_folder, "conanrunenv.ps1"), "r", encoding="utf-16") as f:
        run_contents = f.read()
    assert '$env:MYVAR1="some nice content`" with quotes"' in run_contents

    client.run("create .")
    assert "MYPATH1=c:/path/to/ar" in client.out
    assert 'MYVAR1=some nice content" with quotes' in client.out


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows powershell")
@pytest.mark.parametrize("powershell", ["powershell.exe", "pwsh"])
def test_virtualenv_test_package(powershell):
    """ The test_package could crash if not cleaning correctly the test_package
    output folder. This will still crassh if the layout is not creating different build folders
    https://github.com/conan-io/conan/issues/12764
    """
    client = TestClient()
    test_package = textwrap.dedent(r"""
        from conan import ConanFile
        from conan.tools.files import save
        class Test(ConanFile):
            def requirements(self):
                self.requires(self.tested_reference_str)
            def generate(self):
                # Emulates vcvars.bat behavior
                save(self, "myenv.bat", "echo MYENV!!!\nset MYVC_CUSTOMVAR1=PATATA1")
                self.env_scripts.setdefault("build", []).append("myenv.bat")
                save(self, "myps.ps1", "echo MYPS1!!!!\n$env:MYVC_CUSTOMVAR2=\"PATATA2\"")
                self.env_scripts.setdefault("build", []).append("myps.ps1")
            def layout(self):
                self.folders.build = "mybuild"
                self.folders.generators = "mybuild"
            def test(self):
                self.run('mkdir "hello world"')
                self.run("dir")
                self.run('cd "hello world"')
                if self.conf.get("tools.env.virtualenv:powershell"):
                    self.run("set MYVC_CUSTOMVAR2")
                else:
                    self.run("set MYVC_CUSTOMVAR1")
            """)
    client.save({"conanfile.py": GenConanfile("pkg", "1.0"),
                 "test_package/conanfile.py": test_package})
    client.run("create .")
    assert "hello world" in client.out
    assert "MYENV!!!" in client.out
    # The .ps1 is not used by default, only with the powershell conf
    assert "MYPS1!!!!" not in client.out
    assert "MYVC_CUSTOMVAR1=PATATA1" in client.out
    assert "MYVC_CUSTOMVAR2" not in client.out
    # This was crashing because the .ps1 of test_package was not being cleaned
    client.run(f"create . -c tools.env.virtualenv:powershell={powershell}")
    assert "hello world" in client.out
    # Only the .ps1 are used, the .bat are not
    assert "MYENV!!!" not in client.out
    assert "MYPS1!!!!" in client.out
    assert "MYVC_CUSTOMVAR2=PATATA2" in client.out

@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows powershell")
@pytest.mark.tool("ninja")
@pytest.mark.tool("visual_studio", "17")
@pytest.mark.parametrize("powershell", ["powershell.exe", "pwsh"])
def test_vcvars(powershell):
    client = TestClient()
    conanfile = textwrap.dedent(r"""
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout, CMakeToolchain, CMakeDeps
        from conan.tools.env import VirtualBuildEnv

        class Conan(ConanFile):
           settings = "os", "compiler", "build_type", "arch"

           generators = 'CMakeDeps', 'CMakeToolchain'

           def layout(self):
              cmake_layout(self)

           def build(self):
              cmake = CMake(self)
              cmake.configure()
              cmake.build()
    """)
    hello_cpp = gen_function_cpp(name="main")
    cmakelists = gen_cmakelists(appname="hello", appsources=["hello.cpp"])
    client.save({"conanfile.py": conanfile, "hello.cpp": hello_cpp, "CMakeLists.txt": cmakelists})
    powershell_exe = "powershell.exe" if powershell == "powershell" else "pwsh"
    client.run(f"build . -s compiler.version=194 -c tools.env.virtualenv:powershell={powershell} "
               "-c tools.cmake.cmaketoolchain:generator=Ninja")
    client.run_command(rf'{powershell_exe} -Command ".\build\Release\generators\conanbuild.ps1; dir env:"')
    #check the conanbuid.ps1 activation message
    assert "conanvcvars.ps1: Activated environment" in client.out
    #check that the new env variables are set
    assert "VSCMD_ARG_VCVARS_VER" in client.out

    client.run_command(rf'{powershell_exe} -Command ".\build\Release\generators\conanvcvars.ps1"')
    assert client.out.strip() == "conanvcvars.ps1: Activated environment"

    conanbuild = client.load(r".\build\Release\generators\conanbuild.ps1")
    vcvars_ps1 = client.load(r".\build\Release\generators\conanvcvars.ps1")
    #check that the conanvcvars.ps1 is being added to the conanbuild.ps1
    assert "conanvcvars.ps1" in conanbuild
    #check that the conanvcvars.ps1 is setting the environment
    assert "conanvcvars.bat" in vcvars_ps1



@pytest.mark.skipif(platform.system() != "Windows", reason="Test for powershell")
@pytest.mark.parametrize("powershell", ["powershell.exe", "pwsh", "powershell.exe -NoProfile", "pwsh -NoProfile"])
def test_concatenate_build_and_run_env(powershell):
    # this tests that if we have both build and run env, they are concatenated correctly when using
    # powershell
    client = TestClient(path_with_spaces=True)
    compiler_bat = "@echo off\necho MYTOOL {}!!\n"
    conanfile = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.files import copy
        class Pkg(ConanFile):
            exports_sources = "*"
            package_type = "application"
            def package(self):
                copy(self, "*", self.build_folder, os.path.join(self.package_folder, "bin"))
        """)

    num_deps = 2
    for i in range(num_deps):
        client.save({"conanfile.py": conanfile,
                     "mycompiler{}.bat".format(i): compiler_bat.format(i)})
        client.run("create . --name=pkg{} --version=0.1".format(i))

    conanfile = textwrap.dedent("""\
        from conan import ConanFile
        class Pkg(ConanFile):
            settings = "os"
            tool_requires = "pkg0/0.1"
            requires = "pkg1/0.1"
            generators = "VirtualBuildEnv", "VirtualRunEnv"
        """)

    client.save({"conanfile.py": conanfile}, clean_first=True)
    client.run(f'install . -c tools.env.virtualenv:powershell="{powershell}"')
    conanfile = ConanFileMock()
    conanfile.conf.define("tools.env.virtualenv:powershell", powershell)
    cmd = environment_wrap_command(conanfile,["conanrunenv", "conanbuildenv"],
                                   client.current_folder,"mycompiler0.bat")
    client.run_command(cmd)
    assert "MYTOOL 0!!" in client.out

    cmd = environment_wrap_command(conanfile,["conanrunenv", "conanbuildenv"],
                                   client.current_folder,"mycompiler1.bat")
    client.run_command(cmd)
    assert "MYTOOL 1!!" in client.out


@pytest.mark.skipif(platform.system() != "Windows", reason="Test for powershell")
@pytest.mark.parametrize("powershell", ["pwsh", "powershell.exe"])
def test_powershell_quoting(powershell):
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""\
        from conan import ConanFile
        class Pkg(ConanFile):
            settings = "os"
            name = "pkg"
            version = "0.1"
            def build(self):
                self.run('python -c "print(\\'Hello World\\')"', scope="build")
        """)

    client.save({"conanfile.py": conanfile})
    client.run(f'create . -c tools.env.virtualenv:powershell={powershell}')
    assert "Hello World" in client.out


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
def test_verbosity_flag():
    tc = TestClient()
    tc.run("new cmake_lib -d name=pkg -d version=1.0")
    tc.run('create . -tf="" -c tools.build:verbosity=verbose '
           '-c tools.env.virtualenv:powershell=powershell.exe')

    assert "/verbosity:Detailed" in tc.out
    assert "-verbosity:Detailed" not in tc.out


def test_powershell_deactivation():
    # https://github.com/conan-io/conan/issues/19819
    c = TestClient()
    c.save({"conanfile.txt": ""})
    c.run('install . -c tools.env.virtualenv:powershell=!')
    files = os.listdir(c.current_folder)
    # The .ps1 are always generated, but the unset conf must not break the .bat/.sh being used
    ext = ".bat" if platform.system() == "Windows" else ".sh"
    assert "conanrun" + ext in files
    assert "conanbuild" + ext in files


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows powershell")
@pytest.mark.parametrize("powershell", ["powershell.exe", "pwsh"])
def test_vcvars_ps1_multiline_env_var(powershell):
    # https://github.com/conan-io/conan/issues/20594
    # A multi-line environment variable (e.g. CI_COMMIT_MESSAGE in GitLab CI) must survive
    # conanvcvars.ps1 untouched, without errors or leaking fake variables
    c = TestClient()
    vs_path = os.path.join(c.current_folder, "fake_vs")
    c.save({"conanfile.txt": "[generators]\nVCVars",
            "fake_vs/VC/Auxiliary/Build/vcvarsall.bat": "@echo off"})
    c.run("install . -s os=Windows -s arch=x86_64 -s compiler=msvc -s compiler.version=193 "
          "-s compiler.runtime=dynamic -s build_type=Release "
          "-c tools.env.virtualenv:powershell=True "
          f'-c tools.microsoft.msbuild:installation_path="{vs_path}"')
    c.save({"repro.ps1": textwrap.dedent(r"""
        $ErrorActionPreference = 'Stop'
        $env:MULTILINE = "first line`nrequires cmake/[>=4.2 <5]`nINJECTED=surprise"
        .\conanvcvars.ps1
        Write-Host "INJECTED=[$env:INJECTED]"
        Write-Host "MULTILINE=[$env:MULTILINE]"
        """)})
    c.run_command(f"{powershell} -NoProfile -File repro.ps1")
    assert "INJECTED=[]" in c.out
    assert "MULTILINE=[first line\nrequires cmake/[>=4.2 <5]\nINJECTED=surprise]" in c.out.replace(
        "\r\n", "\n")


@pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows powershell")
@pytest.mark.parametrize("powershell", ["powershell.exe", "pwsh"])
def test_vcvars_ps1_non_ascii_env_var(powershell):
    # https://github.com/conan-io/conan/pull/20604#issuecomment
    # Characters outside the console code page (950 here) must not be changed by conanvcvars.ps1
    client = TestClient()
    vs_path = os.path.join(client.current_folder, "fake_vs")
    client.save({"conanfile.txt": "[generators]\nVCVars",
                 "fake_vs/VC/Auxiliary/Build/vcvarsall.bat": "@echo off"})
    client.run("install . -s os=Windows -s arch=x86_64 -s compiler=msvc -s compiler.version=193 "
               "-s compiler.runtime=dynamic -s build_type=Release -c tools.env.virtualenv:powershell=True "
               f'-c tools.microsoft.msbuild:installation_path="{vs_path}"')
    client.save({"repro.ps1": textwrap.dedent(r"""
        $env:NON_ASCII = "caf" + [char]0xE9 + " " + [char]::ConvertFromUtf32(0x1F600)
        $env:NON_ASCII_ONE = [string][char]0xE9
        $before = $env:NON_ASCII
        .\conanvcvars.ps1
        Write-Host "SAME=[$($env:NON_ASCII -eq $before)]"
        Write-Host "ONE=[$($env:NON_ASCII_ONE -eq [string][char]0xE9)]"
        """)})
    client.run_command(f"chcp 950 >nul && {powershell} -NoProfile -File repro.ps1")
    assert "SAME=[True]" in client.out
    assert "ONE=[True]" in client.out
