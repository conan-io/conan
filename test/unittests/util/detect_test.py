import os
from unittest import mock
from unittest.mock import patch
import pytest

from conan.internal.api.detect.detect_api import detect_suncc_compiler, \
    detect_intel_compiler, detect_emcc_compiler, detect_default_compiler, default_compiler_version, \
    detect_intel_compiler_mode
from conan.internal.api.profile.detect import detect_defaults_settings
from conan.internal.model.version import Version
from conan.test.utils.mocks import RedirectedTestOutput
from conan.test.utils.tools import redirect_output
from conan.test.utils.env import environment_update


@pytest.fixture
def no_compiler_detection():
    # Some tests only check the detected os and arch, avoid the (slow) real compilers detection
    with mock.patch("conan.internal.api.profile.detect.detect_default_compiler",
                    return_value=(None, None, None)):
        yield


class TestDetect:
    @pytest.mark.usefixtures("no_compiler_detection")
    @mock.patch("platform.machine", return_value="")
    def test_detect_empty_arch(self, _):
        result = detect_defaults_settings()
        result = dict(result)
        assert "arch" not in result

    @pytest.mark.parametrize("processor,bitness,version,expected_arch", [
        ['powerpc', '64', '7.1.0.0', 'ppc64'],
        ['powerpc', '32', '7.1.0.0', 'ppc32'],
        ['rs6000', None, '4.2.1.0', 'ppc32']
    ])
    @pytest.mark.usefixtures("no_compiler_detection")
    def test_detect_aix(self, processor, bitness, version, expected_arch):
        with mock.patch("platform.machine", mock.MagicMock(return_value='XXXXXXXXXXXX')), \
                mock.patch("platform.processor", mock.MagicMock(return_value=processor)), \
                mock.patch("platform.system", mock.MagicMock(return_value='AIX')), \
                mock.patch("conan.internal.api.detect.detect_api._get_aix_conf",
                           mock.MagicMock(return_value=bitness)), \
                mock.patch('subprocess.check_output', mock.MagicMock(return_value=version)):
            result = detect_defaults_settings()
            result = dict(result)
            assert "AIX" == result['os']
            assert expected_arch == result['arch']

    @pytest.mark.parametrize("machine,expected_arch", [
        ['arm64', 'armv8'],
        ['i386', 'x86'],
        ['i686', 'x86'],
        ['i86pc', 'x86'],
        ['amd64', 'x86_64'],
        ['aarch64', 'armv8'],
        ['sun4v', 'sparc']
    ])
    @pytest.mark.usefixtures("no_compiler_detection")
    def test_detect_arch(self, machine, expected_arch):
        with mock.patch("platform.machine", mock.MagicMock(return_value=machine)):
            result = detect_defaults_settings()
            result = dict(result)
            assert expected_arch == result['arch']

    @mock.patch("conan.internal.api.detect.detect_api.detect_clang_compiler",
                return_value=("clang", Version("9"), "clang"))
    def test_detect_clang_gcc_toolchain(self, _):
        output = RedirectedTestOutput()
        with redirect_output(output):
            with environment_update({"CC": "clang-9 --gcc-toolchain=/usr/lib/gcc/x86_64-linux-gnu"}):
                detect_defaults_settings()
                assert "CC and CXX: clang-9 --gcc-toolchain" in output


@pytest.mark.parametrize("version_return,expected_version", [
    ["cc.exe (Rev3, Built by MSYS2 project) 14.1.0", "14.1.0"],
    ["g++ (Conan-Build-gcc--binutils-2.42) 14.1.0", "14.1.0"],
    ["gcc.exe (x86_64-posix-seh-rev0, Built by MinGW-Builds project) 15.1.0", "15.1.0"],
    ["gcc.exe (x86_64-posix-seh-rev0, Built by MinGW-Builds project) 15.15.0", "15.15.0"],
    ["gcc (crosstool-NG 1.27.0) 13.3.0", "13.3.0"],
    ["gcc (crosstool-NG 1.27.0) 13.3", "13.3"],
    ["gcc (GCC) 4.8.1", "4.8.1"],
    ["clang version 18.1.0rc (https://github.com/llvm/llvm-project.git 4612...a09e)", "18.1.0"],
    ["cc.exe (Rev3, Built by MSYS2 project) 14.0", "14.0"],
    ["clang version 18 (https://github.com/llvm/llvm-project.git 4612...8a09e)", "18"],
    ["cc.exe (Rev3, Built by MSYS2 project) 14", "14"],
    ["cc.exe 14.2", "14.2"],
    ["cc1 14.2", "14.2"],
])
@patch("conan.internal.api.detect.detect_api.detect_runner")
def test_detect_cc_versioning(detect_runner_mock, version_return, expected_version):
    detect_runner_mock.return_value = 0, version_return
    with environment_update({"CC": "/usr/bin/cc"}):
        compiler, installed_version, compiler_exe = detect_default_compiler()
    # Using private _value attribute to compare the str that reaches it, so no space issues arise
    assert installed_version._value == Version(expected_version)._value
    assert installed_version == Version(expected_version)


@pytest.mark.parametrize("function,version_return,expected_version", [
    [detect_suncc_compiler, "Sun C 5.13", ('sun-cc', Version("5.13"), 'cc')],
    [detect_intel_compiler, "Intel C++ Compiler 2025.0", ('intel-cc', Version("2025.0"), 'icx')],
    [detect_emcc_compiler,
     "emcc (Emscripten gcc/clang-like replacement + linker emulating GNU ld) 4.0.22 (0f3d2e62bccf8e14497ff19e05a1202c51eb0c65)",
     ('emcc', Version("4.0.22"), 'emcc')],
    [detect_emcc_compiler,
     "shared:INFO: (Emscripten: Running sanity checks)\n" +
     "emcc (Emscripten gcc/clang-like replacement + linker emulating GNU ld) 4.0.22 (0f3d2e62bccf8e14497ff19e05a1202c51eb0c65)",
     ('emcc', Version("4.0.22"), 'emcc')],
])
def test_detect_compiler(function, version_return, expected_version):
    """
    :type function: Callable
    """
    with mock.patch("conan.internal.api.detect.detect_api.detect_runner",
                    mock.MagicMock(return_value=(0, version_return))):
        ret = function()
        assert ret == expected_version


@pytest.mark.parametrize("output,expected", [
    ("Intel C++ Compiler 2026.2.1 Build 20261118", "2026.2"),
    ("Intel C++ Compiler 2025.0.4", "2025.0"),
    ("Intel C++ Compiler 2030.12.3", "2030.12"),
    ("Intel C++ Compiler 2026", "2026"),
])
def test_detect_intel_version(output, expected):
    with mock.patch("conan.internal.api.detect.detect_api.detect_runner", return_value=(0, output)):
        compiler, version, executable = detect_intel_compiler()
    assert compiler == "intel-cc"
    assert executable == "icx"
    assert str(version) == expected


@pytest.mark.parametrize("version,expected", [
    ("2026.2.1", "2026.2"),
    ("2025.0.4", "2025.0"),
    ("2030.12.3", "2030.12"),
    ("2026", "2026"),
])
def test_default_intel_compiler_version(version, expected):
    assert str(default_compiler_version("intel-cc", Version(version))) == expected


@pytest.mark.parametrize("executable,cxx,expected", [
    ("icx", None, "icx"),
    ("icpx", None, "icx"),
    ('"ICX-CL.EXE"', None, "icx"),
    (os.path.join("compiler directory", "icx.exe"), None, "icx"),
    ("icx", os.path.join("compiler directory", "dpcpp.exe"), "dpcpp"),
    ("dpcpp", None, "dpcpp"),
    ("dpcpp-cl.exe", None, "dpcpp"),
    ("custom-icx", None, None),
])
def test_detect_intel_compiler_mode(executable, cxx, expected):
    with environment_update({"CXX": cxx}):
        assert detect_intel_compiler_mode(executable) == expected


def test_other_compilers_do_not_get_intel_mode():
    with mock.patch("conan.internal.api.profile.detect.detect_default_compiler",
                    return_value=("clang", Version("18"), "clang")), \
            mock.patch("conan.internal.api.profile.detect.detect_libcxx", return_value=None), \
            environment_update({"CXX": "dpcpp"}):
        result = dict(detect_defaults_settings())
    assert "compiler.mode" not in result
