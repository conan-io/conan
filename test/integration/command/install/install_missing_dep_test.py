import pytest

from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient


class TestInstallMissingDependency:

    def test_missing_dep(self):
        client = TestClient()

        # Create deps packages
        dep1_conanfile = GenConanfile("dep1")
        client.save({"conanfile.py": dep1_conanfile}, clean_first=True)
        client.run("create . --name=dep1 --version=1.0 --user=lasote --channel=testing")
        client.run("create . --name=dep1 --version=2.0 --user=lasote --channel=testing")

        dep2_conanfile = GenConanfile("dep2", "1.0").with_require("dep1/1.0@lasote/testing")
        client.save({"conanfile.py": dep2_conanfile}, clean_first=True)
        client.run("create . --user=lasote --channel=testing")

        # Create final package
        # foo -------------> dep1/1.0
        #   \ -> dep2/1.0---->/
        conanfile = GenConanfile("foo", "1.0").with_require("dep1/1.0@lasote/testing")\
                                              .with_require("dep2/1.0@lasote/testing")
        client.save({"conanfile.py": conanfile}, clean_first=True)
        client.run("create . --user=lasote --channel=testing")

        # Bump version of one dependency
        # foo -------------> dep1/2.0
        #   \ -> dep2/1.0---->/
        conanfile = GenConanfile("foo", "1.0").with_requirement("dep1/2.0@lasote/testing", force=True) \
                                              .with_require("dep2/1.0@lasote/testing")
        client.save({"conanfile.py": conanfile}, clean_first=True)
        client.run("create . --user=lasote --channel=testing", assert_error=True)
        client.assert_overrides({"dep1/1.0@lasote/testing":
                                ['dep1/2.0@lasote/testing']})

        assert "Can't find a 'dep2/1.0@lasote/testing' package" in client.out
        assert "dep1/2.Y.Z" in client.out

    def test_missing_multiple_dep(self):
        client = TestClient()

        dep1_conanfile = GenConanfile()
        client.save({"conanfile.py": dep1_conanfile}, clean_first=True)
        client.run("export . --name=dep1 --version=1.0")
        client.run("export . --name=dep2 --version=1.0")

        conanfile = GenConanfile().with_require("dep1/1.0").with_require("dep2/1.0")
        client.save({"conanfile.py": conanfile}, clean_first=True)
        client.run("create . --name=pkg --version=1.0", assert_error=True)
        assert "ERROR: Missing prebuilt package for 'dep1/1.0', 'dep2/1.0'" in client.out
        assert "Try to build locally from sources using the '--build=dep1/1.0 --build=dep2/1.0'" in client.out

    @pytest.mark.parametrize("num_deps, hint", [
        (4, "'--build=dep1/1.0 --build=dep2/1.0 --build=dep3/1.0 --build=dep4/1.0'"),
        (5, "'--build=missing'")])
    def test_missing_many_deps_build_hint(self, num_deps, hint):
        client = TestClient()
        client.save({"conanfile.py": GenConanfile()})
        conanfile = GenConanfile()
        for i in range(1, num_deps + 1):
            client.run(f"export . --name=dep{i} --version=1.0")
            conanfile.with_require(f"dep{i}/1.0")
        client.save({"conanfile.py": conanfile})
        client.run("create . --name=pkg --version=1.0", assert_error=True)
        assert f"Try to build locally from sources using the {hint} argument" in client.out
