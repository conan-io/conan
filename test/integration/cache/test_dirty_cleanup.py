from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.tools import TestClient
from conan.internal.util.files import is_dirty, set_dirty

# A dirty item was left in the cache by a command that failed or was killed while writing it. The
# next command removes it and warns


def test_dirty_downloaded_package():
    # A download killed before finishing leaves a dirty package folder, already in the DB
    tc = TestClient(default_server_user=True)
    tc.save({"conanfile.py": GenConanfile("pkg", "1.0")})
    tc.run("create .")
    pref = tc.created_layout().reference
    tc.run("upload * -r=default -c")
    tc.run("remove * -c")
    tc.run("install --requires=pkg/1.0")
    package_folder = tc.get_latest_pkg_layout(pref).package()
    set_dirty(package_folder)

    tc.run("install --requires=pkg/1.0")
    assert f"pkg/1.0: WARN: Package binary is corrupted, removing: {pref.package_id}" \
           in tc.out
    assert "pkg/1.0: Downloaded package revision" in tc.out
    assert not is_dirty(package_folder)
