from unittest.mock import patch

import pytest

from conan.api.subapi.list import _timelimit


@pytest.mark.parametrize("expression, seconds", [("90s", 90),
                                                 ("2m", 2 * 60),
                                                 ("3h", 3 * 3600),
                                                 ("4d", 4 * 86400),
                                                 ("2w", 14 * 86400),
                                                 ("2M", 60 * 86400),
                                                 ("2y", 730 * 86400)])
def test_lru_time_units(expression, seconds):
    now = 1_800_000_000
    with patch("conan.api.subapi.list.timestamp_now", return_value=now):
        assert _timelimit(expression) == now - seconds
