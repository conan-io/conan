import platform
from unittest.mock import MagicMock, patch

from unittest import mock
import pytest
from unittest.mock import PropertyMock

from conan.tools.system.package_manager import Apt, Apk, Dnf, Yum, Brew, Pkg, PkgUtil, Chocolatey, \
    Zypper, PacMan, _SystemPackageManagerTool
from conan.errors import ConanException
from conan.internal.model.settings import Settings
from conan.test.utils.mocks import ConanFileMock, MockSettings


@pytest.mark.parametrize("system, tool", [
    ("Linux", "apt-get"),
    ("Windows", "choco"),
    ("Darwin", "brew"),
    ("Solaris", "pkgutil"),
])
@pytest.mark.skipif(platform.system() != "Linux", reason="Only linux")
def test_package_manager_platform(system, tool):
    with mock.patch("platform.system", return_value=system):
        with mock.patch("distro.id", return_value=''):
            with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
                context_mock.return_value = "host"
                conanfile = ConanFileMock()
                conanfile.settings = Settings()
                manager = _SystemPackageManagerTool(conanfile)
                assert tool == manager.get_default_tool()


@pytest.mark.skipif(platform.system() != "Windows", reason="Only Windows")
def test_msys2():
    with mock.patch("platform.system", return_value="Windows"):
        with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
            context_mock.return_value = "host"
            conanfile = ConanFileMock()
            conanfile.settings = Settings({"os": {"Windows": {"subsystem": ["msys2"]}}})
            conanfile.conf.define("tools.microsoft.bash:subsystem", "msys2")
            manager = _SystemPackageManagerTool(conanfile)
            assert manager.get_default_tool() == "choco"

            conanfile.settings.os = "Windows"
            conanfile.settings.os.subsystem = "msys2"
            manager = _SystemPackageManagerTool(conanfile)
            assert manager.get_default_tool() == "pacman"


@pytest.mark.parametrize("distro, tool", [
    ("ubuntu", "apt-get"),
    ("debian", "apt-get"),
    ("linuxmint", "apt-get"),
    ("pidora", "yum"),
    ("rocky", "dnf"),
    ("almalinux", "dnf"),
    ("oracle", "dnf"),
    ("fedora", "dnf"),
    ("nobara", "dnf"),
    ("arch", "pacman"),
    ("cachyos", "pacman"),
    ("opensuse", "zypper"),
    ("sles", "zypper"),
    ("opensuse", "zypper"),
    ("opensuse-tumbleweed", "zypper"),
    ("opensuse-leap", "zypper"),
    ("opensuse-next_version", "zypper"),
    ("freebsd", "pkg"),
    ("alpine", "apk"),
    ('altlinux', "apt-get"),
    ("astra", 'apt-get'),
    ('elbrus', 'apt-get'),
    ('pop', "apt-get"),
])
@pytest.mark.skipif(platform.system() != "Linux", reason="Only linux")
def test_package_manager_distro(distro, tool):
    with mock.patch("platform.system", return_value="Linux"):
        with mock.patch("distro.id", return_value=distro):
            with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
                context_mock.return_value = "host"
                conanfile = ConanFileMock()
                conanfile.settings = Settings()
                manager = _SystemPackageManagerTool(conanfile)
                assert tool == manager.get_default_tool()


def test_conf_tool_skips_default_detection_message_on_unknown_distro():
    """If ``tools.system.package_manager:tool`` is set, ``get_default_tool`` shall never be invoked"""
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        conanfile = ConanFileMock()
        conanfile.settings = Settings()
        conanfile.conf.define("tools.system.package_manager:tool", "apt-get")
        with mock.patch.object(_SystemPackageManagerTool, "get_default_tool") as get_default_mock:
            Apt(conanfile)
        get_default_mock.assert_not_called()

@pytest.mark.parametrize("use_quiet_check", [True, False])
def test_package_manager_not_found(use_quiet_check):
    """Failed runs surface the shell's error (e.g. command not found) when output is captured."""
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", "apt-get")
    conanfile.conf.define("tools.system.package_manager:mode", "install")

    def fake_run(command, stdout=None, stderr=None, ignore_errors=False, env="", quiet=False, **kwargs):
        if quiet and stderr is not None:
            stderr.write("sh: apt-get: command not found\n")
        return 127

    conanfile.run = fake_run
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)
        with pytest.raises(ConanException) as exc_info:
            if use_quiet_check:
                tool.check(["pkg"])
            else:
                tool.install(["pkg"], check=False)

    msg = str(exc_info.value)
    assert "failed with exit code 127" in msg
    if use_quiet_check:
        assert "stderr:" in msg
        assert "sh: apt-get: command not found" in msg


@pytest.mark.parametrize("sudo, sudo_askpass, expected_str", [
    (True, True, "sudo -A "),
    (True, False, "sudo "),
    (False, True, ""),
    (False, False, ""),
])
def test_sudo_str(sudo, sudo_askpass, expected_str):
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:sudo", sudo)
    conanfile.conf.define("tools.system.package_manager:sudo_askpass", sudo_askpass)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        apt = Apt(conanfile)
    assert apt.sudo_str == expected_str


@pytest.mark.parametrize("recommends, recommends_str", [
    (False, "--no-install-recommends "),
    (True, ""),
])
def test_apt_install_recommends(recommends, recommends_str):
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", "apt-get")
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        apt = Apt(conanfile)
        apt.install(["package1", "package2"], recommends=recommends, check=False)
    assert apt._conanfile.command == "apt-get install -y {}package1 package2".format(recommends_str)


@pytest.mark.parametrize("tool_class",
                         [Apk, Apt, Yum, Dnf, Brew, Pkg, PkgUtil, Chocolatey, PacMan, Zypper])
def test_tools_install_mode_check(tool_class):
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)
        with pytest.raises(ConanException) as exc_info:
            def fake_check(*args, **kwargs):  # noqa
                return ["package1", "package2"]
            from conan.tools.system.package_manager import _SystemPackageManagerTool
            with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
                tool.install(["package1", "package2"])
        assert exc_info.value.args[0] == "System requirements: 'package1, package2' are missing but " \
                                         "can't install because tools.system.package_manager:mode is " \
                                         "'check'.Please update packages manually or set " \
                                         "'tools.system.package_manager:mode' to 'install' in the [conf] " \
                                         "section of the profile, or in the command line using " \
                                         "'-c tools.system.package_manager:mode=install'"


@pytest.mark.parametrize("tool_class, result",
[
    (Apk, "apk update"),
    (Apt, "apt-get update"),
    (Yum, "yum check-update -y"),
    (Dnf, "dnf check-update -y"),
    (Brew, "brew update"),
    (Pkg, "pkg update"),
    (PkgUtil, "pkgutil --catalog"),
    (Chocolatey, "choco outdated"),
    (PacMan, "pacman -Syyu --noconfirm"),
    (Zypper, "zypper --non-interactive ref"),
])
def test_tools_update_mode_install(tool_class, result):
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    for mode in ["check", "install"]:
        conanfile.conf.define("tools.system.package_manager:mode", mode)
        with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
            context_mock.return_value = "host"
            tool = tool_class(conanfile)
            tool.update()
            if mode == "install":
                assert tool._conanfile.command == result
            else:
                # does not run the update when mode check
                assert tool._conanfile.command is None


@pytest.mark.parametrize("tool_class, result", [
    (Yum, "yum check-update -y"),
    (Dnf, "dnf check-update -y"),
])
def test_dnf_yum_return_code_100(tool_class, result):
    # https://github.com/conan-io/conan/issues/11661
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)

        def fake_run(command, win_bash=False, subsystem=None, env=None, ignore_errors=False,  # noqa
                     quiet=False, **kwargs):  # noqa
            assert command == result
            return 100 if "check-update" in command else 0

        conanfile.run = fake_run
        tool.update()

    # check that some random return code fails
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)

        def fake_run(command, win_bash=False, subsystem=None, env=None, ignore_errors=False,
                     quiet=False, **kwargs):
            return 55 if "check-update" in command else 0

        conanfile.run = fake_run
        with pytest.raises(ConanException) as exc_info:
            tool.update()
        assert f"Command '{result}' failed with exit code 55" == str(exc_info.value)


@pytest.mark.parametrize("tool_class, arch_host, result", [
    # Install host package and not cross-compile -> do not add host architecture
    (Apk, 'x86_64', 'apk add --no-cache package1 package2'),
    (Apt, 'x86_64', 'apt-get install -y --no-install-recommends package1 package2'),
    (Yum, 'x86_64', 'yum install -y package1 package2'),
    (Dnf, 'x86_64', 'dnf install -y package1 package2'),
    (Brew, 'x86_64', 'brew install package1 package2'),
    (Pkg, 'x86_64', 'pkg install -y package1 package2'),
    (PkgUtil, 'x86_64', 'pkgutil --install --yes package1 package2'),
    (Chocolatey, 'x86_64', 'choco install --yes package1 package2'),
    (PacMan, 'x86_64', 'pacman -S --noconfirm package1 package2'),
    (Zypper, 'x86_64', 'zypper --non-interactive in package1 package2'),
    # Install host package and cross-compile -> add host architecture
    (Apt, 'x86', 'apt-get install -y --no-install-recommends package1:i386 package2:i386'),
    (Yum, 'x86', 'yum install -y package1.i?86 package2.i?86'),
    (Dnf, 'x86', 'dnf install -y package1.i?86 package2.i?86'),
    (Brew, 'x86', 'brew install package1 package2'),
    (Pkg, 'x86', 'pkg install -y package1 package2'),
    (PkgUtil, 'x86', 'pkgutil --install --yes package1 package2'),
    (Chocolatey, 'x86', 'choco install --yes package1 package2'),
    (PacMan, 'x86', 'pacman -S --noconfirm package1-lib32 package2-lib32'),
    (Zypper, 'x86', 'zypper --non-interactive in package1 package2'),
])
def test_tools_install_mode_install_different_archs(tool_class, arch_host, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": arch_host})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)

        def fake_check(*args, **kwargs):  # noqa
            return ["package1", "package2"]
        from conan.tools.system.package_manager import _SystemPackageManagerTool
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
            tool.install(["package1", "package2"])

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, arch_host, result", [
    # Install host package and not cross-compile -> do not add host architecture
    (Apk, 'x86_64', 'apk add --no-cache package1=0.1 package2=0.2'),
    (Apt, 'x86_64', 'apt-get install -y --no-install-recommends package1=0.1 package2=0.2'),
    (Yum, 'x86_64', 'yum install -y package1-0.1 package2-0.2'),
    (Dnf, 'x86_64', 'dnf install -y package1-0.1 package2-0.2'),
    (Brew, 'x86_64', 'brew install package1@0.1 package2@0.2'),
    (Pkg, 'x86_64', 'pkg install -y package1-0.1 package2-0.2'),
    (PkgUtil, 'x86_64', 'pkgutil --install --yes package1@0.1 package2@0.2'),
    (Chocolatey, 'x86_64', 'choco install --yes package1 --version 0.1 package2 --version 0.2'),
    (PacMan, 'x86_64', 'pacman -S --noconfirm package1 package2'),
    (Zypper, 'x86_64', 'zypper --non-interactive in package1=0.1 package2=0.2'),
    # Install host package and cross-compile -> add host architecture
    (Apt, 'x86', 'apt-get install -y --no-install-recommends package1:i386=0.1 package2:i386=0.2'),
    (Yum, 'x86', 'yum install -y package1-0.1.i?86 package2-0.2.i?86'),
    (Dnf, 'x86', 'dnf install -y package1-0.1.i?86 package2-0.2.i?86'),
    (Brew, 'x86', 'brew install package1@0.1 package2@0.2'),
    (Pkg, 'x86', 'pkg install -y package1-0.1 package2-0.2'),
    (PkgUtil, 'x86', 'pkgutil --install --yes package1@0.1 package2@0.2'),
    (Chocolatey, 'x86', 'choco install --yes package1 --version 0.1 package2 --version 0.2'),
    (PacMan, 'x86', 'pacman -S --noconfirm package1-lib32 package2-lib32'),
    (Zypper, 'x86', 'zypper --non-interactive in package1=0.1 package2=0.2'),
])
def test_tools_install_mode_install_different_archs_with_version(tool_class, arch_host, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": arch_host})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)

        def fake_check(*args, **kwargs):  # noqa
            return ["package1=0.1", "package2=0.2"]
        from conan.tools.system.package_manager import _SystemPackageManagerTool
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
            tool.install(["package1=0.1", "package2=0.2"])
    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, arch_host, result", [
    # Install build machine package and not cross-compile -> do not add host architecture
    (Apk, 'x86_64', 'apk add --no-cache package1 package2'),
    (Apt, 'x86_64', 'apt-get install -y --no-install-recommends package1 package2'),
    (Yum, 'x86_64', 'yum install -y package1 package2'),
    (Dnf, 'x86_64', 'dnf install -y package1 package2'),
    (Brew, 'x86_64', 'brew install package1 package2'),
    (Pkg, 'x86_64', 'pkg install -y package1 package2'),
    (PkgUtil, 'x86_64', 'pkgutil --install --yes package1 package2'),
    (Chocolatey, 'x86_64', 'choco install --yes package1 package2'),
    (PacMan, 'x86_64', 'pacman -S --noconfirm package1 package2'),
    (Zypper, 'x86_64', 'zypper --non-interactive in package1 package2'),
    # Install build machine package and cross-compile -> do not add host architecture
    (Apt, 'x86', 'apt-get install -y --no-install-recommends package1 package2'),
    (Yum, 'x86', 'yum install -y package1 package2'),
    (Dnf, 'x86', 'dnf install -y package1 package2'),
    (Brew, 'x86', 'brew install package1 package2'),
    (Pkg, 'x86', 'pkg install -y package1 package2'),
    (PkgUtil, 'x86', 'pkgutil --install --yes package1 package2'),
    (Chocolatey, 'x86', 'choco install --yes package1 package2'),
    (PacMan, 'x86', 'pacman -S --noconfirm package1 package2'),
    (Zypper, 'x86', 'zypper --non-interactive in package1 package2'),
])
def test_tools_install_mode_install_to_build_machine_arch(tool_class, arch_host, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": arch_host})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)

        def fake_check(*args, **kwargs):  # noqa
            return ["package1", "package2"]
        from conan.tools.system.package_manager import _SystemPackageManagerTool
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
            tool.install(["package1", "package2"], host_package=False)

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, arch_host, result", [
    # Install build machine package and not cross-compile -> do not add host architecture
    (Apk, 'x86_64', 'apk add --no-cache package1=0.1 package2=0.2'),
    (Apt, 'x86_64', 'apt-get install -y --no-install-recommends package1=0.1 package2=0.2'),
    (Yum, 'x86_64', 'yum install -y package1-0.1 package2-0.2'),
    (Dnf, 'x86_64', 'dnf install -y package1-0.1 package2-0.2'),
    (Brew, 'x86_64', 'brew install package1@0.1 package2@0.2'),
    (Pkg, 'x86_64', 'pkg install -y package1-0.1 package2-0.2'),
    (PkgUtil, 'x86_64', 'pkgutil --install --yes package1@0.1 package2@0.2'),
    (Chocolatey, 'x86_64', 'choco install --yes package1 --version 0.1 package2 --version 0.2'),
    (PacMan, 'x86_64', 'pacman -S --noconfirm package1 package2'),
    (Zypper, 'x86_64', 'zypper --non-interactive in package1=0.1 package2=0.2'),
    # Install build machine package and cross-compile -> do not add host architecture
    (Apt, 'x86', 'apt-get install -y --no-install-recommends package1=0.1 package2=0.2'),
    (Yum, 'x86', 'yum install -y package1-0.1 package2-0.2'),
    (Dnf, 'x86', 'dnf install -y package1-0.1 package2-0.2'),
    (Brew, 'x86', 'brew install package1@0.1 package2@0.2'),
    (Pkg, 'x86', 'pkg install -y package1-0.1 package2-0.2'),
    (PkgUtil, 'x86', 'pkgutil --install --yes package1@0.1 package2@0.2'),
    (Chocolatey, 'x86', 'choco install --yes package1 --version 0.1 package2 --version 0.2'),
    (PacMan, 'x86', 'pacman -S --noconfirm package1 package2'),
    (Zypper, 'x86', 'zypper --non-interactive in package1=0.1 package2=0.2'),
])
def test_tools_install_mode_install_to_build_machine_arch_with_version(tool_class, arch_host, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": arch_host})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)

        def fake_check(*args, **kwargs):  # noqa
            return ["package1=0.1", "package2=0.2"]
        from conan.tools.system.package_manager import _SystemPackageManagerTool
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
            tool.install(["package1=0.1", "package2=0.2"], host_package=False)

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, result", [
    # cross-compile but arch_names=None -> do not add host architecture
    # https://github.com/conan-io/conan/issues/12320 because the package is archless
    (Apt, 'apt-get install -y --no-install-recommends package1 package2'),
    (Yum, 'yum install -y package1 package2'),
    (Dnf, 'dnf install -y package1 package2'),
    (PacMan, 'pacman -S --noconfirm package1 package2'),
])
def test_tools_install_archless(tool_class, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86"})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile, arch_names={})

        def fake_check(*args, **kwargs):  # noqa
            return ["package1", "package2"]
        from conan.tools.system.package_manager import _SystemPackageManagerTool
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
            tool.install(["package1", "package2"])

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, result", [
    # cross-compile but arch_names=None -> do not add host architecture
    # https://github.com/conan-io/conan/issues/12320 because the package is archless
    (Apt, 'apt-get install -y --no-install-recommends package1=0.1 package2=0.2'),
    (Yum, 'yum install -y package1-0.1 package2-0.2'),
    (Dnf, 'dnf install -y package1-0.1 package2-0.2'),
    (PacMan, 'pacman -S --noconfirm package1 package2'),
])
def test_tools_install_archless_with_version(tool_class, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86"})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile, arch_names={})

        def fake_check(*args, **kwargs):  # noqa
            return ["package1=0.1", "package2=0.2"]
        from conan.tools.system.package_manager import _SystemPackageManagerTool
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(side_effect=fake_check)):
            tool.install(["package1=0.1", "package2=0.2"])

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, result", [
    (Apk, 'apk info -e package'),
    (Apt, r"dpkg-query -W -f='${Architecture}\n' package | grep -qEx '(amd64|all)'"),
    (Yum, 'rpm -q package'),
    (Dnf, 'rpm -q package'),
    (Brew, 'test -n "$(brew ls --versions package)"'),
    (Pkg, 'pkg info package'),
    (PkgUtil, 'test -n "`pkgutil --list package`"'),
    (Chocolatey, 'choco list --exact package | findstr /c:"1 packages installed."'),
    (PacMan, 'pacman -Qi package'),
    (Zypper, 'rpm -q package'),
])
def test_tools_check(tool_class, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)
        tool.check(["package"])

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, result", [
    (Apk, 'apk info package | grep "0.1"'),
    (Apt, r"dpkg-query -W -f='${Architecture} ${Version}\n' package | grep -qEx '(amd64|all) 0.1'"),
    (Yum, 'rpm -q package-0.1'),
    (Dnf, 'rpm -q package-0.1'),
    (Brew, 'brew list --versions package | grep "0.1"'),
    (Pkg, 'pkg info package | grep "Version: 0.1"'),
    (PkgUtil, 'test -n "`pkgutil --list package`"'),
    (Chocolatey, 'choco list --local-only package | findstr /i "0.1"'),
    (PacMan, 'pacman -Qi package'),
    (Zypper, 'rpm -q package-0.1'),
])
def test_tools_check_with_version(tool_class, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)
        tool.check(["package=0.1"])

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, result", [
    (Apt, r"dpkg-query -W -f='${Architecture}\n' package | grep -qEx '(amd64|all)'"),
])
@pytest.mark.parametrize("arch_host", [
    'x86_64',
    'x86',
])
def test_tools_apt_check_install_to_build_machine_arch(tool_class, arch_host, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": arch_host})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)
        tool.check(["package"], host_package=False)

    assert tool._conanfile.command == result


@pytest.mark.parametrize("tool_class, result", [
    (Apt, r"dpkg-query -W -f='${Architecture} ${Version}\n' package | grep -qEx '(amd64|all) 0.1'"),
])
@pytest.mark.parametrize("arch_host", [
    'x86_64',
    'x86',
])
def test_tools_apt_check_install_to_build_machine_arch_with_version(tool_class, arch_host, result):
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": arch_host})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", tool_class.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = tool_class(conanfile)
        tool.check(["package=0.1"], host_package=False)

    assert tool._conanfile.command == result


@pytest.mark.parametrize("package, check_cmd", [
    ("libc6:i386", r"dpkg-query -W -f='${Architecture}\n' libc6 | grep -qEx '(i386|all)'"),
    ("libc6:i386=2.39-0ubuntu8.7",
     r"dpkg-query -W -f='${Architecture} ${Version}\n' libc6 | grep -qEx '(i386|all) 2.39-0ubuntu8.7'"),
])
def test_tools_apt_explicit_arch_suffix(package, check_cmd):
    # https://github.com/conan-io/conan/issues/20012
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86_64"})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", Apt.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)
        tool.check([package], host_package=False)
    assert tool._conanfile.command == check_cmd

    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=[])):
            tool = Apt(conanfile)
            tool.install([package], host_package=False)
    assert "apt-get install" not in (tool._conanfile.command or "")

    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=[package])):
            tool = Apt(conanfile)
            tool.install([package], host_package=False)
    install_name = tool.get_package_name(package, host_package=False)
    assert tool._conanfile.command == (
        f"apt-get install -y --no-install-recommends {install_name}")


def test_tools_yum_explicit_arch_suffix():
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86_64"})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", Yum.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Yum(conanfile)
        tool.check(["glibc.i?86"], host_package=False)
    assert tool._conanfile.command == "rpm -q glibc.i?86"

    tool.check(["libfoo.bar"], host_package=False)
    assert tool._conanfile.command == "rpm -q libfoo.bar"

    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=["glibc.i?86"])):
            tool = Yum(conanfile)
            tool.install(["glibc.i?86"], host_package=False)
    assert tool._conanfile.command == "yum install -y glibc.i?86"

    tool.check(["glibc.i686"], host_package=False)
    assert tool._conanfile.command == "rpm -q glibc.i686"

    tool.check(["glibc.i?86=1.2"], host_package=False)
    assert tool._conanfile.command == "rpm -q glibc.i?86-1.2"


def test_tools_apt_explicit_arch_suffix_invalid():
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", Apt.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)
        tool.check(["libc6:foo"], host_package=False)
    assert (tool._conanfile.command ==
            r"dpkg-query -W -f='${Architecture}\n' libc6 | grep -qEx '(foo|all)'")


def test_tools_apt_explicit_arch_suffix_cross_build():
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86"})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", Apt.tool_name)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)
        tool.check(["libc6:arm64"], host_package=True)
    assert (tool._conanfile.command ==
            r"dpkg-query -W -f='${Architecture}\n' libc6 | grep -qEx '(arm64|all)'")

    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=["libc6:arm64"])):
            tool = Apt(conanfile)
            tool.install(["libc6:arm64"], host_package=True)
    assert tool._conanfile.command == "apt-get install -y --no-install-recommends libc6:arm64"


def test_tools_apt_explicit_arch_suffix_multiple_packages():
    conanfile = ConanFileMock()
    conanfile.settings = MockSettings({"arch": "x86_64"})
    conanfile.settings_build = MockSettings({"arch": "x86_64"})
    conanfile.conf.define("tools.system.package_manager:tool", Apt.tool_name)
    conanfile.conf.define("tools.system.package_manager:mode", "install")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)
        packages = ["libc6:i386", "libstdc++6:i386"]
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=packages)):
            tool.install(packages, host_package=False)
    assert (tool._conanfile.command ==
            "apt-get install -y --no-install-recommends libc6:i386 libstdc++6:i386")


@pytest.mark.parametrize("build_only, key", [(False, "install"), (True, "build_install")])
def test_tools_install_build_only_recorded_separately(build_only, key):
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", "apt-get")
    conanfile.conf.define("tools.system.package_manager:mode", "report")
    if build_only:
        conanfile._conan_build_system_requirements = True
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        Apt(conanfile).install(["cmake"])
    assert conanfile.system_requires == {"apt-get": {key: ["cmake"]}}


def _apt_conanfile(mode):
    conanfile = ConanFileMock()
    conanfile.settings = Settings()
    conanfile.conf.define("tools.system.package_manager:tool", "apt-get")
    conanfile.conf.define("tools.system.package_manager:mode", mode)
    return conanfile


def test_tools_install_substitutes_installed_only_success():
    conanfile = _apt_conanfile("check")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)

        def fake_check(self, packages, *args, **kwargs):  # noqa
            return ["a"] if packages == ["a"] else []
        with patch.object(_SystemPackageManagerTool, 'check', fake_check):
            tool.install_substitutes(["a"], ["b"])
    assert conanfile.system_requires["apt-get"] == {"install": ["a", "b"], "missing": ["a"],
                                                    "installed": ["b"]}


def test_tools_install_substitutes_all_fail_nothing_installed():
    conanfile = _apt_conanfile("check")
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)

        def fake_check(self, packages, *args, **kwargs):  # noqa
            return list(packages)
        with patch.object(_SystemPackageManagerTool, 'check', fake_check):
            with pytest.raises(ConanException):
                tool.install_substitutes(["a"], ["b"])
    assert conanfile.system_requires["apt-get"] == {"install": ["a", "b"], "missing": ["a", "b"]}


@pytest.mark.parametrize("mode", ["check", "install"])
def test_tools_install_failure_nothing_installed(mode):
    conanfile = _apt_conanfile(mode)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)

        def fake_check(self, packages, *args, **kwargs):  # noqa
            return list(packages)
        failing_run = MagicMock(side_effect=ConanException("install command failed"))
        with patch.object(_SystemPackageManagerTool, 'check', fake_check), \
                patch.object(_SystemPackageManagerTool, '_conanfile_run', failing_run):
            with pytest.raises(ConanException):
                tool.install(["a"])
    assert conanfile.system_requires["apt-get"] == {"install": ["a"], "missing": ["a"]}


@pytest.mark.parametrize("mode, installed", [("report", None), ("report-installed", ["b"])])
def test_tools_install_report_modes_installed(mode, installed):
    conanfile = _apt_conanfile(mode)
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        tool = Apt(conanfile)
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=["a"])):
            tool.install(["a", "b"])
    assert conanfile.system_requires["apt-get"]["install"] == ["a", "b"]
    assert conanfile.system_requires["apt-get"].get("installed") == installed


@pytest.mark.parametrize("build_only, requested, installed",
                         [(False, "install", "installed"), (True, "build_install", "build_installed")])
def test_tools_install_build_only_installed_separately(build_only, requested, installed):
    conanfile = _apt_conanfile("check")
    if build_only:
        conanfile._conan_build_system_requirements = True
    with mock.patch('conan.ConanFile.context', new_callable=PropertyMock) as context_mock:
        context_mock.return_value = "host"
        with patch.object(_SystemPackageManagerTool, 'check', MagicMock(return_value=[])):
            Apt(conanfile).install(["cmake"])
    assert conanfile.system_requires == {"apt-get": {requested: ["cmake"], "missing": [],
                                                     installed: ["cmake"]}}
