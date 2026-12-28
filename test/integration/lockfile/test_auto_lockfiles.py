import json
import os
import textwrap

import pytest

from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient

def test_auto_metadata_lockfile():
    """ POC: A conan.lock that is stored in recipe metadata and used later while resolving graph
    """
    c = TestClient(default_server_user=True)
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[*]")})
    c.run("create dep --version=0.1")
    c.run("create pkg")  # captures lockfile in metadata
    assert "pkg/0.1: Updating metadata lockfile" in c.out

    c.run("create dep --version=0.2")

    assert "conan.lock" not in os.listdir(c.current_folder)
    c.run("install --requires=pkg/0.1")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.2" not in c.out
    assert "dep/0.1" in c.out

    # It should also work when downloading from remote
    c.save({}, clean_first=True)
    c.run("upload * -c -r=default")
    c.run("remove * -c")
    c.run("install --requires=pkg/0.1")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.2" not in c.out
    assert "dep/0.1" in c.out

    c.run("remove * -c")
    c.run("install --requires=pkg/0.1 -cc core.lockfile:embed=[]", assert_error=True)
    # Fails with binary missing
    assert "ERROR: Missing prebuilt package for 'pkg/0.1'" in c.out
    assert "pkg/0.1: Using lockfile from metadata" not in c.out
    assert "dep/0.2" in c.out
    assert "dep/0.1" not in c.out


def test_build_missing_uses_locked_dependencies():
    """ User story: pkg/0.1 is released for Linux, built with dep/0.1. Later, dep/0.2 is published,
    and then a Windows binary of pkg/0.1 is needed. Building the missing binary must use dep/0.1,
    because it was locked in the lockfile embedded in the pkg recipe, and not the newer dep/0.2
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[*]")
                                                          .with_settings("os")})
    c.run("create dep --version=0.1")
    c.run("create pkg -s os=Linux")  # captures the lockfile in the recipe metadata
    assert "pkg/0.1: Updating metadata lockfile" in c.out

    c.run("create dep --version=0.2")

    # The Windows binary doesn't exist, it is built, with the dependencies of the lockfile
    c.run("install --requires=pkg/0.1 -s os=Windows --build=missing:pkg*")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "pkg/0.1: Package '" in c.out and "' built" in c.out
    assert "dep/0.1" in c.out
    assert "dep/0.2" not in c.out

    # Control: without the lockfile feature, the newer dep/0.2 would have been used
    c.run("install --requires=pkg/0.1 -s os=Windows --build=missing:pkg* "
          "-cc core.lockfile:embed=[]")
    assert "Using lockfile from metadata" not in c.out
    assert "pkg/0.1: Package '" in c.out and "' built" in c.out
    assert "dep/0.2" in c.out
    assert "dep/0.1" not in c.out


def test_build_from_source_uses_locked_dependencies():
    """ User story: pkg/0.1 is released, built with dep/0.1. Later, dep/0.2 is published, and the
    binary of pkg/0.1 is rebuilt from source with --build=pkg*. It must be built with dep/0.1,
    because it was locked in the lockfile embedded in the pkg recipe, so it is the same binary
    that was released, and not a new one with the newer dep/0.2
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[*]")})
    # The package_id of "pkg" depends on the version of "dep" that it was built with
    pkg_id_dep01 = "59205ba5b14b8f4ebc216a6c51a89553021e82c1"
    pkg_id_dep02 = "77a47ad3ac4949d2a8dbb85f46a1939e16996022"
    c.run("create dep --version=0.1")
    c.run("create pkg")  # captures the lockfile in the recipe metadata
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    c.assert_listed_binary({"pkg/0.1": (pkg_id_dep01, "Build")})

    c.run("create dep --version=0.2")

    c.run("install --requires=pkg/0.1 --build=pkg*")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    c.assert_listed_binary({"pkg/0.1": (pkg_id_dep01, "Build")})
    assert f"pkg/0.1: Package '{pkg_id_dep01}' built" in c.out
    assert "dep/0.1" in c.out
    assert "dep/0.2" not in c.out

    # Control: without the lockfile feature, a different binary with dep/0.2 would have been built
    c.run("install --requires=pkg/0.1 --build=pkg* -cc core.lockfile:embed=[]")
    assert "Using lockfile from metadata" not in c.out
    c.assert_listed_binary({"pkg/0.1": (pkg_id_dep02, "Build")})
    assert f"pkg/0.1: Package '{pkg_id_dep02}' built" in c.out
    assert "dep/0.2" in c.out
    assert "dep/0.1" not in c.out


@pytest.mark.parametrize("override", [False, True])
def test_downstream_override(override):
    """
    The downstream lockfile should always have priority.
    Even if the packaged lockfile forces 0.2, if the downstream consumer wants 0.1, it will
    force 0.1. It works for override and regular requires too
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[*]"),
            "app/conanfile.py": GenConanfile("app", "0.1").with_requirement("pkg/0.1")
                                                          .with_requirement("dep/[<0.2]",
                                                                            override=override)})
    c.run("create dep --version=0.1")
    c.run("create dep --version=0.2")
    c.run("create pkg")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    assert "dep/0.2" in c.out
    assert "dep/0.1" not in c.out

    # verify that the in-recipe lockfile works
    c.run("create dep --version=0.3")
    c.run("install --requires=pkg/0.1")
    assert "dep/0.2" in c.out
    assert "dep/0.3" not in c.out

    # But the consumer will have higher priority
    c.run("install app --build=missing")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    # This metadata lockfile will contain now both dep/0.1 and dep/0.2 locked
    # This is not bad per-se, recipe will still default to latest dep/0.2
    assert "dep/0.2" not in c.out
    assert "dep/0.1" in c.out

    c.run("create app")
    c.run("install --requires=app/0.1")
    assert "app/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.2" not in c.out
    assert "dep/0.1" in c.out


def test_diamond():
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkga/conanfile.py": GenConanfile("pkga", "0.1").with_requires("dep/[*]"),
            "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("dep/[*]"),
            "app/conanfile.py": GenConanfile("app", "0.1").with_requires("pkga/0.1", "pkgb/0.1")})
    c.run("create dep --version=0.1")
    c.run("create pkga")
    assert "pkga/0.1: Updating metadata lockfile" in c.out
    c.run("create dep --version=0.2")
    c.run("create pkgb")
    assert "pkgb/0.1: Updating metadata lockfile" in c.out

    c.run("create dep --version=0.3")  # This should never be used

    # First resolved wins, in this case dep/0.1
    c.run("install app --build=missing")
    assert "pkga/0.1: Using lockfile from metadata" in c.out
    assert "pkgb/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.1" in c.out
    assert "dep/0.2" not in c.out

    c.save({"app/conanfile.py": GenConanfile("app", "0.1").with_requires("pkgb/0.1", "pkga/0.1")})
    # First resolved wins, in this case dep/0.2
    c.run("install app --build=missing")
    assert "pkga/0.1: Using lockfile from metadata" in c.out
    assert "pkgb/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.2" in c.out
    assert "dep/0.1" not in c.out

    # we can package app itself
    c.run("create app")
    assert "pkga/0.1: Using lockfile from metadata" in c.out
    assert "pkgb/0.1: Using lockfile from metadata" in c.out

    # And when installed, it will recover the lockfile of app, but not pkga and pkgb
    c.run("install --requires=app/0.1")
    assert "app/0.1: Using lockfile from metadata" in c.out
    assert "pkga/0.1: Using lockfile from metadata" not in c.out
    assert "pkgb/0.1: Using lockfile from metadata" not in c.out

    assert "dep/0.1" not in c.out
    assert "dep/0.2" in c.out


def test_tree():
    # app -> pkga/0.1 -> depa/*
    #  \---> pkgb/0.1 -> depb/*
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"depa/conanfile.py": GenConanfile("depa"),
            "depb/conanfile.py": GenConanfile("depb"),
            "pkga/conanfile.py": GenConanfile("pkga", "0.1").with_requires("depa/[*]"),
            "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("depb/[*]"),
            "app/conanfile.py": GenConanfile("app", "0.1").with_requires("pkga/0.1", "pkgb/0.1")})
    c.run("create depa --version=0.1")
    c.run("create pkga")
    assert "pkga/0.1: Updating metadata lockfile" in c.out
    c.run("create depb --version=0.1")
    c.run("create pkgb")
    assert "pkgb/0.1: Updating metadata lockfile" in c.out

    c.run("create depa --version=0.2")  # This should never be used
    c.run("create depb --version=0.2")  # This should never be used

    c.run("install app")
    assert "pkga/0.1: Using lockfile from metadata" in c.out
    assert "pkgb/0.1: Using lockfile from metadata" in c.out
    assert "depa/0.1" in c.out
    assert "depb/0.1" in c.out
    assert "depa/0.2" not in c.out
    assert "depb/0.2" not in c.out

    # Swapping the order of requires, same result
    c.save({"app/conanfile.py": GenConanfile("app", "0.1").with_requires("pkgb/0.1", "pkga/0.1")})
    c.run("install app")
    assert "pkga/0.1: Using lockfile from metadata" in c.out
    assert "pkgb/0.1: Using lockfile from metadata" in c.out
    assert "depa/0.1" in c.out
    assert "depb/0.1" in c.out
    assert "depa/0.2" not in c.out
    assert "depb/0.2" not in c.out

    # we can package app itself
    c.run("create app")
    assert "pkga/0.1: Using lockfile from metadata" in c.out
    assert "pkgb/0.1: Using lockfile from metadata" in c.out
    # And when installed, it will recover the lockfile of app, but not pkga and pkgb
    c.run("install --requires=app/0.1")
    assert "app/0.1: Using lockfile from metadata" in c.out
    assert "pkga/0.1: Using lockfile from metadata" not in c.out
    assert "pkgb/0.1: Using lockfile from metadata" not in c.out
    assert "depa/0.1" in c.out
    assert "depb/0.1" in c.out
    assert "depa/0.2" not in c.out
    assert "depb/0.2" not in c.out


def test_embed_tool_requires():
    """ User story: a tool-require that is built from source also stores its lockfile, so the
    next time that the tool is built, it uses the same dependencies
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "tool/conanfile.py": GenConanfile("tool", "0.1").with_requires("dep/[*]"),
            "app/conanfile.py": GenConanfile("app", "0.1").with_tool_requires("tool/0.1")})
    c.run("create dep --version=0.1")
    c.run("export tool")
    c.run("install app --build=missing")
    assert "tool/0.1: Updating metadata lockfile" in c.out
    assert "dep/0.1" in c.out

    c.run("create dep --version=0.2")

    c.run("install app --build=tool*")
    assert "tool/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.1" in c.out
    assert "dep/0.2" not in c.out


def test_embed_modes():
    """ User story: "read" and "build" are independent. The CI can only "build" the lockfiles, and
    the consumers can only "read" them
    """
    c = TestClient()
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[*]")})
    c.run("create dep --version=0.1")

    c.save_home({"global.conf": "core.lockfile:embed=['read']"})
    c.run("create pkg")
    assert "Updating metadata lockfile" not in c.out

    c.save_home({"global.conf": "core.lockfile:embed=['build']"})
    c.run("create pkg")
    assert "pkg/0.1: Updating metadata lockfile" in c.out

    c.run("create dep --version=0.2")

    # The consumers only read the lockfile
    c.save_home({"global.conf": "core.lockfile:embed=['read']"})
    c.run("install --requires=pkg/0.1")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "dep/0.1" in c.out
    assert "dep/0.2" not in c.out

    # Without "read" the lockfile is not used
    c.save_home({"global.conf": "core.lockfile:embed=['build']"})
    c.run("install --requires=pkg/0.1", assert_error=True)
    assert "ERROR: Missing prebuilt package for 'pkg/0.1'" in c.out
    assert "Using lockfile from metadata" not in c.out
    assert "dep/0.2" in c.out
    assert "dep/0.1" not in c.out


@pytest.mark.parametrize("command", ["graph info", "graph build-order"])
def test_update_vulnerable_transitive_dependency(command):
    """ User story: app uses pkg/0.1, that depends on dep. The binary of pkg/0.1 was built with
    dep/1.0.0, which is locked in the lockfile embedded in the pkg recipe. Then a vulnerability is
    found in dep/1.0.0 and it is fixed in dep/1.0.1, which doesn't need a new binary of pkg/0.1.
    Running the graph commands that analyze the binaries, with the "update" mode, updates the
    lockfile of pkg/0.1 without building anything
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[>=1.0 <2]"),
            "app/conanfile.py": GenConanfile("app", "0.1").with_requires("pkg/0.1")})
    c.run("create dep --version=1.0.0")
    c.run("create pkg")  # captures the lockfile in the recipe metadata
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile = json.loads(c.load(os.path.join(c.stdout.strip(), ".conan", "conan.lock")))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.0", "pkg/0.1"]

    # The fix is published, but the consumers keep using the vulnerable one, it is locked
    c.run("create dep --version=1.0.1")
    c.run("install app")
    assert "dep/1.0.0" in c.out
    assert "dep/1.0.1" not in c.out

    # The security team updates the lockfile of pkg, without "read", so the graph resolves the fix
    c.save_home({"global.conf": "core.lockfile:embed=['update']"})
    c.run(f"{command} app")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    assert str(c.out).count("Updating metadata lockfile") == 1  # Only pkg is updated
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile = json.loads(c.load(os.path.join(c.stdout.strip(), ".conan", "conan.lock")))
    # "update" merges, the old reference is not removed, but the new one is the one used
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["dep/1.0.0", "dep/1.0.1", "pkg/0.1"]

    # Nothing changes if the update is repeated
    c.run(f"{command} app")
    assert "Updating metadata lockfile" not in c.out

    # The consumers use the fix, without building pkg again
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.run("install app")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "dep/1.0.1" in c.out
    assert "dep/1.0.0" not in c.out
    assert "- Build" not in c.out


def test_update_only_vulnerable_transitive_dependency():
    """ User story: app uses pkg/1.0, that has several transitive dependencies: liba, libb and,
    through libb, libc and vuln. All of them have newer versions, but only vuln/1.0.1 is the fix
    for a vulnerability found in vuln/1.0.0. The security team doesn't want to introduce the other
    newer versions, so it gets a local lockfile of the current graph, adds the fix to it, and
    then uses it with the "update" and "clean" modes, to replace the vulnerable version by the fix
    in the embedded lockfiles, without introducing the rest of the new versions, and without
    leaving the vulnerable version in the embedded lockfiles
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"liba/conanfile.py": GenConanfile("liba"),
            "libb/conanfile.py": GenConanfile("libb").with_requires("libc/[>=1.0 <2]",
                                                                    "vuln/[>=1.0 <2]"),
            "libc/conanfile.py": GenConanfile("libc"),
            "vuln/conanfile.py": GenConanfile("vuln"),
            "pkg/conanfile.py": GenConanfile("pkg", "1.0").with_requires("liba/[>=1.0 <2]",
                                                                         "libb/[>=1.0 <2]"),
            "app/conanfile.py": GenConanfile("app", "1.0").with_requires("pkg/1.0")})
    c.run("create liba --version=1.0.0")
    c.run("create libc --version=1.0.0")
    c.run("create vuln --version=1.0.0")
    c.run("create libb --version=1.0.0")
    c.run("create pkg")  # captures the lockfile in the recipe metadata

    # There are newer versions of everything, including the fix for the vulnerable vuln/1.0.0
    c.run("create liba --version=1.1.0")
    c.run("create libc --version=1.1.0")
    c.run("create vuln --version=1.0.1")
    c.run("create libb --version=1.1.0")

    # Without the embedded lockfile all the newer versions would be used, with it, none of them
    c.run("graph info app -cc core.lockfile:embed=[]")
    assert "liba/1.1.0" in c.out
    assert "libb/1.1.0" in c.out
    assert "libc/1.1.0" in c.out
    assert "vuln/1.0.1" in c.out
    c.run("install app")
    assert "pkg/1.0: Using lockfile from metadata" in c.out
    assert "liba/1.0.0" in c.out
    assert "libb/1.0.0" in c.out
    assert "libc/1.0.0" in c.out
    assert "vuln/1.0.0" in c.out
    assert "1.1.0" not in c.out
    assert "vuln/1.0.1" not in c.out

    # The security team gets a local lockfile of the current graph, without any update
    c.save_home({"global.conf": "core.lockfile:embed=['read']"})
    c.run("graph info app --lockfile-out=local.lock")
    lockfile = json.loads(c.load("local.lock"))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["liba/1.0.0", "libb/1.0.0", "libc/1.0.0", "pkg/1.0", "vuln/1.0.0"]

    # And adds only the fix to the local lockfile
    c.run("lock add --requires=vuln/1.0.1 --lockfile=local.lock --lockfile-out=local.lock")
    lockfile = json.loads(c.load("local.lock"))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["liba/1.0.0", "libb/1.0.0", "libc/1.0.0", "pkg/1.0", "vuln/1.0.0", "vuln/1.0.1"]

    # The graph resolved with the local lockfile only has the fix, and replaces the contents of
    # the recipes lockfiles with it, only the ones that have changed
    c.save_home({"global.conf": "core.lockfile:embed=['update', 'clean']"})
    c.run("graph info app --lockfile=local.lock")
    assert "vuln/1.0.1" in c.out
    assert "vuln/1.0.0" not in c.out
    assert "1.1.0" not in c.out
    assert "pkg/1.0: Updating metadata lockfile" in c.out
    assert "libb/1.0.0: Updating metadata lockfile" in c.out
    assert str(c.out).count("Updating metadata lockfile") == 2  # liba and libc don't change
    c.run("cache path pkg/1.0 --folder=metadata")
    lockfile = json.loads(c.load(os.path.join(c.stdout.strip(), ".conan", "conan.lock")))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["liba/1.0.0", "libb/1.0.0", "libc/1.0.0", "pkg/1.0", "vuln/1.0.1"]
    c.run("cache path libb/1.0.0 --folder=metadata")
    lockfile = json.loads(c.load(os.path.join(c.stdout.strip(), ".conan", "conan.lock")))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["libb/1.0.0", "libc/1.0.0", "vuln/1.0.1"]

    # The consumers use the fix, and keep using the older versions of the rest, without building
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.run("install app")
    assert "pkg/1.0: Using lockfile from metadata" in c.out
    assert "vuln/1.0.1" in c.out
    assert "vuln/1.0.0" not in c.out
    assert "liba/1.0.0" in c.out
    assert "libb/1.0.0" in c.out
    assert "libc/1.0.0" in c.out
    assert "1.1.0" not in c.out
    assert "- Build" not in c.out


def test_update_vulnerable_dependency_multiple_configurations():
    """ User story: pkg/0.1 has binaries for Linux and Windows, built with the vulnerable dep/1.0.0,
    that is locked in the lockfile embedded in the pkg recipe, together with extra/1.0, which is
    only used in Windows. The fix is dep/1.0.1. The first configuration updates the lockfile with
    "update" and "clean", to discard the vulnerable dep/1.0.0. The next configurations only
    "update", to aggregate their dependencies to the ones of the previous configurations
    """
    conanfile = textwrap.dedent("""
        from conan import ConanFile

        class Pkg(ConanFile):
            name = "pkg"
            version = "0.1"
            settings = "os"

            def requirements(self):
                self.requires("dep/[>=1.0 <2]")
                if self.settings.os == "Windows":
                    self.requires("extra/[>=1.0 <2]")
        """)
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "extra/conanfile.py": GenConanfile("extra"),
            "pkg/conanfile.py": conanfile})
    c.run("create dep --version=1.0.0")
    c.run("create extra --version=1.0")
    c.run("create pkg -s os=Linux")  # captures the lockfile in the recipe metadata
    c.run("create pkg -s os=Windows")  # merges its dependencies in the lockfile
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile_path = os.path.join(c.stdout.strip(), ".conan", "conan.lock")
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["dep/1.0.0", "extra/1.0", "pkg/0.1"]

    c.run("create dep --version=1.0.1")

    # First configuration: "update" and "clean", only the dependencies of Linux remain
    c.save_home({"global.conf": "core.lockfile:embed=['update', 'clean']"})
    c.run("graph build-order --requires=pkg/0.1 -s os=Linux")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.1", "pkg/0.1"]

    # Next configurations: only "update", their dependencies are aggregated
    c.save_home({"global.conf": "core.lockfile:embed=['update']"})
    c.run("graph build-order --requires=pkg/0.1 -s os=Windows")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["dep/1.0.1", "extra/1.0", "pkg/0.1"]

    # All configurations use the fix, without building pkg again
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.run("install --requires=pkg/0.1 -s os=Linux")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "dep/1.0.1" in c.out
    assert "dep/1.0.0" not in c.out
    assert "- Build" not in c.out
    c.run("install --requires=pkg/0.1 -s os=Windows")
    assert "dep/1.0.1" in c.out
    assert "dep/1.0.0" not in c.out
    assert "extra/1.0" in c.out
    assert "- Build" not in c.out


def test_update_only_existing_lockfiles():
    """ User story: the "update" mode only updates the lockfiles that already exist in the recipes.
    To also create them for the recipes that don't have one, the "add" mode is needed
    """
    c = TestClient()
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[>=1.0 <2]")})
    c.run("create dep --version=1.0.0")
    c.run("create pkg")  # no lockfile feature, so pkg has no lockfile in its metadata
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile_path = os.path.join(c.stdout.strip(), ".conan", "conan.lock")
    assert not os.path.isfile(lockfile_path)

    c.save_home({"global.conf": "core.lockfile:embed=['update']"})
    c.run("graph info --requires=pkg/0.1")
    assert "Updating metadata lockfile" not in c.out
    assert not os.path.isfile(lockfile_path)

    c.save_home({"global.conf": "core.lockfile:embed=['add']"})
    c.run("graph info --requires=pkg/0.1")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.0", "pkg/0.1"]

    # "add" doesn't modify the existing lockfiles, only "update" does
    c.run("create dep --version=1.0.1")
    c.run("graph info --requires=pkg/0.1")
    assert "pkg/0.1: Updating metadata lockfile" not in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.0", "pkg/0.1"]

    c.save_home({"global.conf": "core.lockfile:embed=['update']"})
    c.run("graph info --requires=pkg/0.1")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["dep/1.0.0", "dep/1.0.1", "pkg/0.1"]


def test_update_does_not_apply_to_packages_to_build():
    """ User story: the "update" mode doesn't update the lockfile of the packages that have to be
    built. That is what the "build" mode does for them, before building the package, and it also
    creates the lockfile if there is none
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[>=1.0 <2]")})
    c.run("create dep --version=1.0.0")
    c.run("create pkg")
    c.run("create dep --version=1.0.1")
    c.run("remove pkg/0.1:* -c")  # the binary of pkg is missing now
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile_path = os.path.join(c.stdout.strip(), ".conan", "conan.lock")

    c.save_home({"global.conf": "core.lockfile:embed=['update']"})
    c.run("graph info --requires=pkg/0.1")
    assert "Updating metadata lockfile" not in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.0", "pkg/0.1"]

    c.save_home({"global.conf": "core.lockfile:embed=['build']"})
    c.run("install --requires=pkg/0.1 --build=missing:pkg*")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["dep/1.0.0", "dep/1.0.1", "pkg/0.1"]


def test_clean_alone():
    """ User story: the "clean" mode alone leaves the existing lockfiles empty, they don't lock
    anything anymore. They are not removed, to be able to propagate the empty lockfile when the
    metadata is uploaded. It never creates a lockfile
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[>=1.0 <2]")})
    c.run("create dep --version=1.0.0")
    c.run("create pkg")
    c.run("create dep --version=1.0.1")
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile_path = os.path.join(c.stdout.strip(), ".conan", "conan.lock")

    c.run("install --requires=pkg/0.1")
    assert "dep/1.0.0" in c.out
    assert "dep/1.0.1" not in c.out

    c.save_home({"global.conf": "core.lockfile:embed=['clean']"})
    c.run("graph info --requires=pkg/0.1")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert lockfile.get("requires", []) == []

    # The empty lockfile doesn't lock anything
    c.save_home({"global.conf": "core.lockfile:embed=['read']"})
    c.run("install --requires=pkg/0.1")
    assert "pkg/0.1: Using lockfile from metadata" in c.out
    assert "dep/1.0.1" in c.out
    assert "dep/1.0.0" not in c.out

    # There is nothing to clean in a package without lockfile
    os.remove(lockfile_path)
    c.save_home({"global.conf": "core.lockfile:embed=['clean']"})
    c.run("graph info --requires=pkg/0.1")
    assert not os.path.isfile(lockfile_path)


def test_clean_keeps_all_the_contexts_of_a_recipe():
    """ User story: lib/1.0 is both a requirement and a tool_require of app, so it is in two nodes
    of the graph, one for each context. Updating its lockfile with "update" and "clean" keeps the
    dependencies of both contexts, the second node doesn't discard what the first one added
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "lib/conanfile.py": GenConanfile("lib", "1.0").with_requires("dep/[>=1.0 <2]"),
            "app/conanfile.py": GenConanfile("app", "1.0").with_requires("lib/1.0")
                                                           .with_tool_requires("lib/1.0")})
    c.run("create dep --version=1.0.0")
    c.run("create lib")
    c.run("create dep --version=1.0.1")

    c.save_home({"global.conf": "core.lockfile:embed=['update', 'clean']"})
    c.run("graph info app")
    assert str(c.out).count("lib/1.0: Updating metadata lockfile") == 1  # saved only once
    c.run("cache path lib/1.0 --folder=metadata")
    lockfile = json.loads(c.load(os.path.join(c.stdout.strip(), ".conan", "conan.lock")))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.1", "lib/1.0"]
    assert sorted(r.split("#")[0] for r in lockfile["build_requires"]) == ["dep/1.0.1", "lib/1.0"]


def test_embed_ignores_editables_and_platform_requires():
    """ User story: only the recipes in the cache have an embedded lockfile. The editable packages,
    that live in the user project, and the platform_requires, that don't have a recipe, are never
    changed by any of the modes, not even by "clean"
    """
    lockfile = '{"version": "0.5", "requires": ["dep/1.0"]}'
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['build', 'update', 'add', 'clean']"})
    c.save({"pkg/conanfile.py": GenConanfile("pkg", "1.0"),
            "pkg/metadata/.conan/conan.lock": lockfile,
            "app/conanfile.py": GenConanfile("app", "1.0").with_requires("pkg/1.0", "tool/1.0"),
            "profile": "[platform_requires]\ntool/1.0"})
    c.run("editable add pkg")
    c.run("graph info app -pr:h=profile")
    assert "Updating metadata lockfile" not in c.out
    assert c.load("pkg/metadata/.conan/conan.lock") == lockfile


def test_build_always_merges():
    """ User story: the "build" mode merges the dependencies of the new binary into the existing
    lockfile. To replace the lockfile, the "clean" mode is also necessary, it empties the lockfile
    before building the package
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"dep/conanfile.py": GenConanfile("dep"),
            "pkg/conanfile.py": GenConanfile("pkg", "0.1").with_requires("dep/[>=1.0 <2]")})
    c.run("create dep --version=1.0.0")
    c.run("create pkg")
    c.run("create dep --version=1.0.1")
    c.run("cache path pkg/0.1 --folder=metadata")
    lockfile_path = os.path.join(c.stdout.strip(), ".conan", "conan.lock")

    # Without "read", the new binary is built with the latest dep/1.0.1, and merged
    c.save_home({"global.conf": "core.lockfile:embed=['build']"})
    c.run("create pkg")
    assert "pkg/0.1: Updating metadata lockfile" in c.out
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["dep/1.0.0", "dep/1.0.1", "pkg/0.1"]

    # With "clean", the old dep/1.0.0 is gone
    c.save_home({"global.conf": "core.lockfile:embed=['build', 'clean']"})
    c.run("create pkg")
    lockfile = json.loads(c.load(lockfile_path))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == ["dep/1.0.1", "pkg/0.1"]


def test_concurrent_builds_keep_all_configurations_in_lockfile():
    """ User story: pkg/0.1 is built for Linux and Windows at the same time by two CI agents, each
    one with its own cache. The lockfile embedded in the recipe metadata is shared by all the
    binaries of the recipe, and uploading the metadata replaces the lockfile in the server. If
    every agent changed the lockfile when building its configuration, the last agent to upload
    would overwrite the dependencies added by the other one. So before building anything, an
    orchestrator analyzes all the configurations with the "build" mode, to have the dependencies
    of all of them in the lockfile, and uploads the recipe with it just once. Then the agents
    build concurrently, without having to change the lockfile, and upload their binaries
    """
    conanfile = textwrap.dedent("""
        from conan import ConanFile

        class Pkg(ConanFile):
            name = "pkg"
            version = "0.1"
            settings = "os"

            def requirements(self):
                if self.settings.os == "Windows":
                    self.requires("windep/[>=1.0 <2]")
                else:
                    self.requires("linuxdep/[>=1.0 <2]")
        """)
    orchestrator = TestClient(default_server_user=True)
    orchestrator.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    orchestrator.save({"linuxdep/conanfile.py": GenConanfile("linuxdep", "1.0"),
                       "windep/conanfile.py": GenConanfile("windep", "1.0"),
                       "pkg/conanfile.py": conanfile})
    orchestrator.run("create linuxdep")
    orchestrator.run("create windep")
    orchestrator.run("upload * -r=default -c")

    # The orchestrator analyzes all the configurations, and uploads the recipe just once
    orchestrator.run("export pkg")
    orchestrator.run("graph build-order --requires=pkg/0.1 -s os=Linux --build=missing")
    orchestrator.run("graph build-order --requires=pkg/0.1 -s os=Windows --build=missing")
    orchestrator.run("upload pkg/0.1 -r=default --only-recipe -c")

    linux = TestClient(servers=orchestrator.servers, inputs=["admin", "password"])
    linux.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    windows = TestClient(servers=orchestrator.servers, inputs=["admin", "password"])
    windows.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})

    # Both agents start from the same recipe and metadata, before any of them has built
    linux.run("download pkg/0.1 -r=default --only-recipe")
    windows.run("download pkg/0.1 -r=default --only-recipe")

    # Both agents build their configuration at the same time
    linux.run("install --requires=pkg/0.1 -r=default -s os=Linux --build=missing")
    assert "linuxdep/1.0" in linux.out
    assert "Updating metadata lockfile" not in linux.out
    windows.run("install --requires=pkg/0.1 -r=default -s os=Windows --build=missing")
    assert "windep/1.0" in windows.out
    assert "Updating metadata lockfile" not in windows.out

    # Both agents upload their binaries with the metadata, one after the other
    linux.run("upload pkg/0.1 -r=default -c")
    windows.run("upload pkg/0.1 -r=default -c")

    # The lockfile in the server still has the dependencies of both configurations
    consumer = TestClient(servers=orchestrator.servers, inputs=["admin", "password"])
    consumer.run("download pkg/0.1 -r=default --only-recipe")
    consumer.run("cache path pkg/0.1 --folder=metadata")
    lockfile = json.loads(consumer.load(os.path.join(consumer.stdout.strip(), ".conan",
                                                     "conan.lock")))
    assert sorted(r.split("#")[0] for r in lockfile["requires"]) == \
           ["linuxdep/1.0", "pkg/0.1", "windep/1.0"]


def test_same_recipe_with_different_overrides():
    r""" User story: toolb/0.1, always the same revision, is used by three tool_requires that
    don't agree on the version of its toolc requirement
    pkga -> toola/0.1 -> toolb/0.1 -> toolc/0.1
                \------override-----> toolc/0.2
    pkgb -> toola/0.2 -> toolb/0.1 -> toolc/0.1
                \------override-----> toolc/0.3
    pkgc -> toola/0.3 -> toolb/0.1 -> toolc/0.1
    The lockfile embedded in toolb/0.1 is shared by all of them, but the overrides belong to the
    toola that defines them, so the lockfile doesn't store them, and one toola doesn't impose its
    override to the others
    """
    c = TestClient()
    c.save_home({"global.conf": "core.lockfile:embed=['read', 'build']"})
    c.save({"toolc/conanfile.py": GenConanfile("toolc"),
            "toolb/conanfile.py": GenConanfile("toolb", "0.1").with_requires("toolc/0.1"),
            "toola/conanfile.py": GenConanfile("toola", "0.1").with_requirement("toolb/0.1")
                                                              .with_requirement("toolc/0.2",
                                                                                override=True),
            "toola2/conanfile.py": GenConanfile("toola", "0.2").with_requirement("toolb/0.1")
                                                               .with_requirement("toolc/0.3",
                                                                                 override=True),
            "toola3/conanfile.py": GenConanfile("toola", "0.3").with_requirement("toolb/0.1"),
            "pkga/conanfile.py": GenConanfile("pkga", "0.1").with_tool_requires("toola/0.1"),
            "pkgb/conanfile.py": GenConanfile("pkgb", "0.1").with_requires("pkga/0.1")
                                                            .with_tool_requires("toola/0.2"),
            "pkgc/conanfile.py": GenConanfile("pkgc", "0.1").with_requires("pkgb/0.1")
                                                            .with_tool_requires("toola/0.3")})
    c.run("create toolc --version=0.1")
    c.run("create toolc --version=0.2")
    c.run("create toolc --version=0.3")
    c.run("create toolb")
    c.run("create toola --build=missing")
    c.run("create toola2 --build=missing")
    c.run("create toola3 --build=missing")
    # toola/0.3 doesn't override anything, it uses the toolc/0.1 of toolb, not the one of toola/0.1
    assert "toolc/0.1#" in c.out
    assert "toolc/0.2#" not in c.out

    # The lockfile of toolb has the toolc of the 3 toola, but not their overrides
    c.run("cache path toolb/0.1 --folder=metadata")
    lockfile = json.loads(c.load(os.path.join(c.stdout.strip(), ".conan", "conan.lock")))
    assert [r.split("#")[0] for r in lockfile["requires"]] == \
           ["toolc/0.3", "toolc/0.2", "toolc/0.1", "toolb/0.1"]
    assert "overrides" not in lockfile

    # toolb/0.1 alone still uses its own toolc/0.1
    c.run("graph info --requires=toolb/0.1")
    assert "toolc/0.1#" in c.out
    assert "toolc/0.2#" not in c.out

    # And the binaries of the 3 toola are the ones that pkga, pkgb and pkgc need
    c.run("create pkga")
    c.run("create pkgb")
    c.run("create pkgc")
