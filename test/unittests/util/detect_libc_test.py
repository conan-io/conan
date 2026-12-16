from unittest import mock

import pytest

from conan.internal.api.detect.detect_api import _parse_gnu_libc, _parse_musl_libc, \
    _detect_gnu_libc, _detect_musl_libc, _get_aix_conf


class TestDetectLibc:
    @pytest.mark.parametrize("ldd_output,expected_glibc_version",
        [
            [
                """ldd (Debian GLIBC 2.36-9+rpt2+deb12u4) 2.36
Copyright (C) 2022 Free Software Foundation, Inc.
This is free software; see the source for copying conditions.  There is NO
warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
Written by Roland McGrath and Ulrich Drepper.""",
                "2.36",
            ],
            [
                """ldd (Ubuntu GLIBC 2.35-0ubuntu3.6) 2.35
Copyright (C) 2022 Free Software Foundation, Inc.
This is free software; see the source for copying conditions.  There is NO
warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
Written by Roland McGrath and Ulrich Drepper.""",
                "2.35",
            ],
            [
                """ldd (GNU libc) 2.38
Copyright (C) 2023 Free Software Foundation, Inc.
This is free software; see the source for copying conditions.  There is NO
warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
Written by Roland McGrath and Ulrich Drepper.""",
                "2.38",
            ],
            [
                """musl libc (x86_64)
Version 1.2.4_git20230717
Dynamic Program Loader
Usage: /lib/ld-musl-x86_64.so.1 [options] [--] pathname""",
                None,
            ],
        ]
    )
    def test_parse_gnu_libc(self, ldd_output, expected_glibc_version):
        parsed_glibc_version = _parse_gnu_libc(ldd_output)
        assert expected_glibc_version == parsed_glibc_version

    @pytest.mark.parametrize("ldd_output,expected_musl_libc_version",
        [
            [
                """musl libc (x86_64)
Version 1.2.4
Dynamic Program Loader
Usage: /lib/ld-musl-x86_64.so.1 [options] [--] pathname""",
                "1.2.4",
            ],
            [
                """musl libc (x86_64)
Version 1.2.4_git20230717
Dynamic Program Loader
Usage: /lib/ld-musl-x86_64.so.1 [options] [--] pathname""",
                "1.2.4_git20230717",
            ],
            [
                """ldd (Debian GLIBC 2.36-9+rpt2+deb12u4) 2.36
Copyright (C) 2022 Free Software Foundation, Inc.
This is free software; see the source for copying conditions.  There is NO
warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
Written by Roland McGrath and Ulrich Drepper.""",
                None,
            ],
            [
                """ldd (GNU libc) 2.38
Copyright (C) 2023 Free Software Foundation, Inc.
This is free software; see the source for copying conditions.  There is NO
warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
Written by Roland McGrath and Ulrich Drepper.""",
                None,
            ],
        ]
    )
    def test_parse_musl_libc(self, ldd_output, expected_musl_libc_version):
        parsed_musl_libc_version = _parse_musl_libc(ldd_output)
        assert expected_musl_libc_version == parsed_musl_libc_version

    def test_detect_gnu_libc(self):
        def fake_conan_run(command, stdout=None, stderr=None, **kwargs):
            stdout.write("ldd (GNU libc) 2.38\nCopyright (C) 2023 Free Software Foundation, Inc.")
            return 0

        with mock.patch("platform.system", return_value="Linux"), \
                mock.patch("conan.internal.api.detect.detect_api.conan_run", fake_conan_run):
            assert _detect_gnu_libc() == "2.38"

    def test_detect_gnu_libc_command_fails(self):
        # musl "ldd --version" prints to stderr and returns an error, it is not glibc
        def fake_conan_run(command, stdout=None, stderr=None, **kwargs):
            stderr.write("musl libc (x86_64)\nVersion 1.2.4\nDynamic Program Loader")
            return 1

        with mock.patch("platform.system", return_value="Linux"), \
                mock.patch("conan.internal.api.detect.detect_api.conan_run", fake_conan_run):
            assert _detect_gnu_libc() is None

    def test_detect_musl_libc(self):
        # musl "ldd" prints the banner to stderr and returns an error code
        def fake_conan_run(command, stdout=None, stderr=None, **kwargs):
            stderr.write("musl libc (x86_64)\nVersion 1.2.4\nDynamic Program Loader")
            return 1

        with mock.patch("platform.system", return_value="Linux"), \
                mock.patch("conan.internal.api.detect.detect_api.conan_run", fake_conan_run):
            assert _detect_musl_libc() == "1.2.4"

    def test_detect_musl_libc_not_musl(self):
        def fake_conan_run(command, stdout=None, stderr=None, **kwargs):
            stderr.write("ldd (GNU libc) 2.38\nCopyright (C) 2023 Free Software Foundation, Inc.")
            return 0

        with mock.patch("platform.system", return_value="Linux"), \
                mock.patch("conan.internal.api.detect.detect_api.conan_run", fake_conan_run):
            assert _detect_musl_libc() is None

    def test_get_aix_conf(self):
        def fake_conan_run(command, stdout=None, stderr=None, **kwargs):
            stdout.write("64\n")
            return 0

        with mock.patch("conan.internal.api.detect.detect_api.conan_run", fake_conan_run):
            assert _get_aix_conf("KERNEL_BITMODE") == "64"

    def test_get_aix_conf_command_fails(self):
        def fake_conan_run(command, stdout=None, stderr=None, **kwargs):
            stderr.write("getconf: error")
            return 1

        with mock.patch("conan.internal.api.detect.detect_api.conan_run", fake_conan_run):
            assert _get_aix_conf("KERNEL_BITMODE") is None
