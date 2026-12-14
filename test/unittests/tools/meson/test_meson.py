import textwrap
from unittest import mock

import pytest

from conan.tools.meson import Meson
from conan.internal.model.conf import ConfDefinition
from conan.test.utils.mocks import ConanFileMock, MockSettings
from conan.test.utils.test_files import temp_folder
from conan.tools.meson.helpers import (get_apple_subsystem, to_cstd_flag, to_cppstd_flag,
                                      to_meson_machine)


def test_meson_build():
    c = ConfDefinition()
    c.loads(textwrap.dedent("""\
        tools.build:jobs=10
    """))

    settings = MockSettings({"build_type": "Release",
                             "compiler": "gcc",
                             "compiler.version": "7",
                             "os": "Linux",
                             "arch": "x86_64"})
    conanfile = ConanFileMock()
    conanfile.settings = settings
    conanfile.display_name = 'test'
    conanfile.conf = c.get_conanfile_conf(None)

    meson = Meson(conanfile)
    meson.build()

    assert '-j10' in str(conanfile.command)


@pytest.mark.parametrize("host_os, expected_prefix", [("Android", "/"), ("Linux", "/"),
                                                      ("Windows", "C:/")])
def test_meson_configure_prefix_cross_from_windows(host_os, expected_prefix):
    """Meson>=1.10 checks --prefix with the host machine path rules, so when cross-building from
    Windows to a POSIX host, ``C:/`` is rejected as not absolute (#20470)"""
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"os": host_os})
    conanfile.folders.set_base_generators(temp_folder())
    conanfile.folders.generators = "."
    with mock.patch("platform.system", return_value="Windows"), \
            mock.patch("os.path.abspath", return_value="C:\\"):
        Meson(conanfile).configure()
    assert f"--prefix={expected_prefix}" in str(conanfile.command)


@pytest.mark.parametrize("apple_sdk, subsystem", [
    ("iphoneos", "ios"),
    ("iphonesimulator", "ios-simulator"),
    ("appletvos", "tvos"),
    ("appletvsimulator", "tvos-simulator"),
    ("watchos", "watchos"),
    ("watchsimulator", "watchos-simulator"),
    (None, "macos")
])
def test_meson_subsystem_helper(apple_sdk, subsystem):
    assert get_apple_subsystem(apple_sdk) == subsystem


@pytest.mark.parametrize("cstd, expected", [
    ("gnu23", "gnu23"),
    ("23", "c23"),
    (None, None)
])
def test_meson_to_cstd_flag(cstd, expected):
    assert to_cstd_flag(ConanFileMock(), cstd) == expected


@pytest.mark.parametrize("disabled, cstd, cppstd", [
    (["cstd"], None, "c++17"),
    (["cppstd"], "c11", None),
    (["cstd", "cppstd"], None, None),
])
def test_meson_std_flags_disable_flags(disabled, cstd, cppstd):
    conanfile = ConanFileMock()
    conanfile.conf.define("tools.gnu:disable_flags", disabled)
    assert to_cstd_flag(conanfile, "11") == cstd
    assert to_cppstd_flag(conanfile, "gcc", "12", "17") == cppstd


@pytest.mark.parametrize("compiler, compiler_version, cppstd, expected", [
    ("gcc", "14.0", "26", "c++26"),
    ("gcc", "14.0", "gnu26", "gnu++26"),
    ("gcc", "14.0", "gnu23", "gnu++23"),
    ("gcc", "14.0", "23", "c++23"),
    ("gcc", "15.0", "26", "c++26"),
    ("msvc", "193", "23", "vc++latest"),
    (None, None, "26", "c++26"),
    (None, None, None, None)
])
def test_meson_to_cppstd_flag(compiler, compiler_version, cppstd, expected):
    assert to_cppstd_flag(ConanFileMock(), compiler, compiler_version, cppstd) == expected


@pytest.mark.parametrize("conf_line, expect_strip", [
    (True, True),
    (False, False),
    (['meson'], True),
    (['meson', 'cmake'], True),
    (['autotools', 'cmake'], False),
])
def test_meson_install_strip(conf_line, expect_strip):
    """``tools.build:install_strip`` as True or a list containing ``meson`` adds ``--strip``."""
    settings = MockSettings({"build_type": "Release",
                             "compiler": "gcc",
                             "compiler.version": "7",
                             "os": "Linux",
                             "arch": "x86_64"})
    conanfile = ConanFileMock()
    conanfile.settings = settings
    conanfile.conf.define("tools.build:install_strip", conf_line)
    conanfile.folders.generators = "."
    conanfile.folders.set_base_generators(temp_folder())
    conanfile.folders.set_base_package(temp_folder())

    meson = Meson(conanfile)
    meson.install()

    assert ('--strip' in str(conanfile.command)) == expect_strip

def test_meson_install_cli_args():
    """When the `cli_args` are provided, the Meson install command should include them.
    """
    c = ConfDefinition()

    settings = MockSettings({"build_type": "Release",
                             "compiler": "gcc",
                             "compiler.version": "7",
                             "os": "Linux",
                             "arch": "x86_64"})
    conanfile = ConanFileMock()
    conanfile.settings = settings
    conanfile.conf = c.get_conanfile_conf(None)
    conanfile.folders.generators = "."
    conanfile.folders.set_base_generators(temp_folder())
    conanfile.folders.set_base_package(temp_folder())

    meson = Meson(conanfile)
    meson.install(cli_args=["--no-rebuild"])

    assert '--no-rebuild' in str(conanfile.command)


@pytest.mark.parametrize("os_, arch, system, cpu_family, cpu", [
    # https://mesonbuild.com/Reference-tables.html#operating-system-names
    # https://mesonbuild.com/Reference-tables.html#cpu-families
    ("Android", "armv7", "android", "arm", "armv7"),
    ("Android", "armv8", "android", "aarch64", "armv8"),
    ("Android", "x86", "android", "x86", "x86"),
    ("Android", "x86_64", "android", "x86_64", "x86_64"),
    ("Linux", "armv7hf", "linux", "arm", "armv7hf"),
    ("Macos", "x86_64", "darwin", "x86_64", "x86_64"),
    ("Macos", "armv8", "darwin", "aarch64", "armv8"),
    ("iOS", "armv7", "darwin", "arm", "armv7"),
    ("iOS", "armv7s", "darwin", "arm", "armv7s"),
    ("iOS", "armv8.3", "darwin", "aarch64", "armv8.3"),
    ("tvOS", "armv8", "darwin", "aarch64", "armv8"),
    ("watchOS", "armv7k", "darwin", "arm", "armv7k"),
    ("watchOS", "armv8_32", "darwin", "aarch64", "armv8_32"),
    ("visionOS", "armv8", "darwin", "aarch64", "armv8"),
    ("Emscripten", "wasm", "emscripten", "wasm32", "wasm32"),
    ("Emscripten", "wasm64", "emscripten", "wasm64", "wasm64"),
])
def test_to_meson_machine(os_, arch, system, cpu_family, cpu):
    assert to_meson_machine(os_, arch) == {"system": system, "cpu_family": cpu_family,
                                           "cpu": cpu, "endian": "little"}
