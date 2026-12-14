import json
import os
from unittest.mock import patch

import pytest

from conan.api.subapi.list import _timelimit
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.test_files import backdate_folder
from conan.test.utils.tools import TestClient


class TestLRU:
    def test_error_lru_remote(self):
        c = TestClient(default_server_user=True)
        c.run("list * --lru=1s -r=default", assert_error=True)
        assert "'--lru' cannot be used in remotes, only in cache" in c.out

    @pytest.mark.parametrize("method", ["list", "remove"])
    def test_cache_clean_lru(self, method):
        c = TestClient()
        c.save({"conanfile.py": GenConanfile()})
        c.run("create . --name=pkg --version=0.1")
        c.run("create . --name=dep --version=0.2")

        backdate_folder(os.path.join(c.cache_folder, "p"))  # LRU = folders mtime
        # This should update the LRU
        c.run("install --requires=pkg/0.1")
        # Removing recipes (+ its binaries) that recipes haven't been used
        if method == "list":
            c.run("list *#* --lru=1s --format=json", redirect_stdout="old.json")
            c.run("remove --list=old.json -c")
        else:
            c.run("remove * --lru=1s -c")
        # Do the checks
        c.run("list *:*#*")
        assert "pkg" in c.out
        assert "da39a3ee5e6b4b0d3255bfef95601890afd80709" in c.out
        assert "dep" not in c.out

        backdate_folder(os.path.join(c.cache_folder, "p"))  # LRU = folders mtime
        # This should update the LRU of the recipe only
        c.run("graph info --requires=pkg/0.1")
        # IMPORTANT: Note the pattern is NOT the same as the equivalent for 'conan remove'
        if method == "list":
            c.run("list *#*:*#* --lru=1s --format=json", redirect_stdout="old.json")
            c.run("remove --list=old.json -c")
        else:
            c.run("remove *:* --lru=1s -c")

        # Check the binary has been removed, but the recipe is still there
        c.run("list *:*")

        assert "pkg" in c.out
        assert "da39a3ee5e6b4b0d3255bfef95601890afd80709" not in c.out
        assert "dep" not in c.out

    def test_lru_just_created(self):
        c = TestClient()
        c.save({"conanfile.py": GenConanfile("pkg", "0.1")})
        c.run("create .")
        c.run("list * --lru=1d", assert_error=True)
        assert "'--lru' must be used with recipe revision pattern" in c.out
        c.run("list *#* --lru=1d")
        assert "pkg/0.1" not in c.out
        # What if no revision, but package id is passed
        c.run("list pkg/0.1:* --lru=1d", assert_error=True)
        assert "'--lru' must be used with package revision pattern" in c.out
        # Doesn't fail, but packages is empty
        c.run("list pkg/0.1:*#* --lru=1d --format=json")
        pkgs = json.loads(c.stdout)
        rev = pkgs["Local Cache"]["pkg/0.1"]["revisions"]["485dad6cb11e2fa99d9afbe44a57a164"]
        assert rev["packages"] == {}

    def test_update_lru_when_used_as_dependency(self):
        """Show that using a recipe as a dependency will update its LRU"""
        c = TestClient()
        c.save({"dep/conanfile.py": GenConanfile("dep", "1.0"),
                "conanfile.py": GenConanfile("app", "1.0").with_require("dep/1.0")})

        c.run("create dep")
        backdate_folder(os.path.join(c.cache_folder, "p"))  # LRU = folders mtime
        c.run("create .")
        # Dep is not removed because its lru was updated as part of the above create
        c.run("remove * --lru=1s -c -f=json", redirect_stdout="removed.json")
        removed = json.loads(c.load("removed.json"))
        assert len(removed["Local Cache"]) == 0

    @pytest.mark.parametrize("expression, seconds", [("90s", 90),
                                                     ("2m", 2 * 60),
                                                     ("3h", 3 * 3600),
                                                     ("4d", 4 * 86400),
                                                     ("2w", 14 * 86400),
                                                     ("2M", 60 * 86400),
                                                     ("2y", 730 * 86400)])
    def test_lru_time_units(self, expression, seconds):
        now = 1_800_000_000
        with patch("conan.api.subapi.list.timestamp_now", return_value=now):
            assert _timelimit(expression) == now - seconds

    def test_lru_invalid_time_unit(self):
        c = TestClient()
        c.run(f"list *#* --lru=1x")
        assert "ERROR: Unrecognized time unit: 'x'" in c.out

    def test_lru_invalid_time_value_edge_cases(self):
        c = TestClient()
        c.run("list *#* --lru=as")
        assert "ERROR: Time value 'a' must be an integer" in c.out
        c.run("list *#* --lru=s")
        assert "ERROR: Time value '' must be an integer" in c.out

    def test_lru_not_in_remotes(self):
        c = TestClient(default_server_user=True)
        c.run("list *#* --lru=1s -r=default", assert_error=True)
        assert "'--lru' cannot be used in remotes, only in cache" in c.out
