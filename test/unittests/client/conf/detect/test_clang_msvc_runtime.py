from unittest import mock

import pytest

from conan.internal.api.detect.detect_api import default_msvc_runtime
from conan.internal.model.version import Version


@pytest.mark.parametrize("ide_version, expected", [("18", "v145"),
                                                   ("17", "v143"),
                                                   ("16", "v142"),
                                                   ("15", "v141"),
                                                   (None, "v143")])
def test_clang_windows_runtime_version(ide_version, expected):
    detected = Version(ide_version) if ide_version else None
    with mock.patch("platform.system", return_value="Windows"):
        with mock.patch("conan.internal.api.detect.detect_api._detect_vs_ide_version",
                        return_value=detected):
            runtime, runtime_version = default_msvc_runtime("clang")
    assert runtime == "dynamic"
    assert runtime_version == expected
