""" ARM64EC (msvc) with autotools and libtool. All the tests need the ARM64/ARM64EC build tools of
Visual Studio.

ARM64EC is a mode of the ARM64 tools, and vcvars cannot select it. Each tool needs an argument:
 - cl.exe: -arm64EC, from architecture_flag() in CFLAGS/CXXFLAGS
 - lib.exe: -machine:ARM64EC, in AR
 - link.exe: -machine:ARM64EC, in _LINK_
"""
import platform
import textwrap

import pytest

from conan.test.utils.tools import TestClient

pytestmark = [
    pytest.mark.tool("visual_studio", "17"),
    pytest.mark.tool("msys2"),
    pytest.mark.skipif(platform.system() != "Windows", reason="Requires Windows")
]

_profile = textwrap.dedent("""
    include(default)
    [settings]
    arch=arm64ec
    compiler.version=194
    [conf]
    tools.microsoft.bash:subsystem=msys2
    tools.microsoft.bash:path=bash.exe
    """)

_only_arm64ec = textwrap.dedent("""\
    #ifndef _M_ARM64EC
    #error "Not compiling for ARM64EC"
    #endif
    """)

_hello_c = _only_arm64ec + "int hello(void) { return 0; }\n"
_main_c = _only_arm64ec + "int hello(void);\nint main(void) { return hello(); }\n"


def _check_dumpbin(out):
    """ The output of "dumpbin -headers" for the static library, the DLL and the executable """
    _, lib, dll, exe = str(out).split("Dump of file ")
    # The objects inside the static library are ARM64EC, not ARM64
    assert "machine (ARM64EC)" in lib
    assert "machine (ARM64)" not in lib
    # An ARM64EC image declares the x64 machine type, to be loaded by the x64 processes
    for image in (dll, exe):
        assert "machine (x64)" in image
        assert "machine (ARM64)" not in image


_configure_ac = textwrap.dedent("""\
    AC_INIT([hello], [1.0], [some@email.com])
    AC_CONFIG_AUX_DIR([build-aux])
    AM_INIT_AUTOMAKE([-Wall foreign])
    AC_PROG_CC
    AM_PROG_AR
    LT_INIT([win32-dll])
    AC_CONFIG_FILES([Makefile])
    AC_OUTPUT
    """)

# It builds both the static library and the DLL. The .def file is necessary because libtool cannot
# read the symbols of ARM64EC objects to export them all
_makefile_am = textwrap.dedent("""\
    lib_LTLIBRARIES = libhello.la
    libhello_la_SOURCES = hello.c
    libhello_la_LDFLAGS = -no-undefined -export-symbols $(srcdir)/hello.def
    bin_PROGRAMS = main
    main_SOURCES = main.c
    main_LDADD = libhello.la
    """)

_build = """
    def build(self):
        autotools = Autotools(self)
        autotools.autoreconf()
        autotools.configure(args=["--enable-static", "--enable-shared"])
        autotools.make()
        self.run("dumpbin -nologo -headers .libs/hello.lib")
        self.run("dumpbin -nologo -headers .libs/hello-0.dll")
        self.run("dumpbin -nologo -headers .libs/main.exe")
"""


@pytest.mark.parametrize("lib, works", [
    ('"lib"', False),
    ('env.vars(self).get("AR", "lib")', True),
], ids=["unchanged", "lib_from_toolchain"])
def test_conancenter_recipe(lib, works):
    """ The msvc block of the ConanCenter recipes, like libiconv. They define AR, because libtool
    calls it as "$AR cr" and lib.exe needs the ar-lib wrapper of automake to understand it. That
    replaces the "lib -machine:ARM64EC" of AutotoolsToolchain.

    The "lib = ..." line is the only change that they need for ARM64EC. It is necessary because
    Conan doesn't define _LIB_, the undocumented variable that lib.exe reads: with it the
    unchanged recipe would work.

    The recipe doesn't need anything for link.exe, but the toolchain has to define _LINK_: libtool
    drops the -arm64EC of CFLAGS and LDFLAGS when it links the DLL, and it fails with LNK1392.
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.gnu import Autotools, AutotoolsToolchain
        from conan.tools.microsoft import is_msvc, unix_path

        class Pkg(ConanFile):
            settings = "os", "arch", "compiler", "build_type"
            win_bash = True

            def generate(self):
                tc = AutotoolsToolchain(self)
                env = tc.environment()
                if is_msvc(self):
                    build_aux_path = os.path.join(self.source_folder, "build-aux")
                    compile_wrapper = unix_path(self, os.path.join(build_aux_path, "compile"))
                    ar_wrapper = unix_path(self, os.path.join(build_aux_path, "ar-lib"))
                    lib = @LIB@
                    env.define("CC", f"{compile_wrapper} cl -nologo")
                    env.define("CXX", f"{compile_wrapper} cl -nologo")
                    env.define("LD", "link -nologo")
                    env.define("AR", f"{ar_wrapper} {lib}")
                    env.define("NM", "dumpbin -symbols")
                    env.define("OBJDUMP", ":")
                    env.define("RANLIB", ":")
                    env.define("STRIP", ":")
                tc.generate(env)
        """).replace("@LIB@", lib) + _build
    client.save({"conanfile.py": conanfile,
                 "configure.ac": _configure_ac,
                 "Makefile.am": _makefile_am,
                 "hello.c": _hello_c,
                 "main.c": _main_c,
                 "hello.def": "EXPORTS\n    hello\n",
                 "profile": _profile})
    client.run("build . -pr=profile", assert_error=not works)
    if works:
        assert "ar-lib lib -machine:ARM64EC" in client.out
        _check_dumpbin(client.out)
    else:
        # AM_PROG_AR cannot create a library with the ARM64EC object of its check
        assert "configure: error: could not determine" in client.out


def test_gnutoolchain_libtool():
    """ The same for a new recipe with GnuToolchain. It always defines AR for msvc, and the recipe
    only has to prepend the wrapper, for any architecture.
    """
    client = TestClient(path_with_spaces=False)
    conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.gnu import Autotools, GnuToolchain

        class Pkg(ConanFile):
            settings = "os", "arch", "compiler", "build_type"
            win_bash = True

            def generate(self):
                tc = GnuToolchain(self)
                tc.extra_env.prepend("AR", "./build-aux/ar-lib")
                tc.generate()
        """) + _build
    client.save({"conanfile.py": conanfile,
                 "configure.ac": _configure_ac,
                 "Makefile.am": _makefile_am,
                 "hello.c": _hello_c,
                 "main.c": _main_c,
                 "hello.def": "EXPORTS\n    hello\n",
                 "profile": _profile})
    client.run("build . -pr=profile")
    assert "ar-lib lib -machine:ARM64EC" in client.out
    _check_dumpbin(client.out)
