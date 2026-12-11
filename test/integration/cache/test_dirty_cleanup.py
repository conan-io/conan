import os
import textwrap

from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import TestClient
from conan.internal.util.files import is_dirty, set_dirty, save

# A dirty item was left in the cache by a command that failed or was killed while writing it. The
# next command removes it and says so with an info, not a warning: there is nothing for the user
# to do, so it must not fail the command with core:warnings_as_errors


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
    assert f"pkg/1.0: Package binary is corrupted, removing: {pref.package_id}" in tc.out
    assert "pkg/1.0: Downloaded package revision" in tc.out
    assert not is_dirty(package_folder)


def test_dirty_build_folder():
    tc = TestClient()
    conanfile = textwrap.dedent("""
        from conan import ConanFile

        class Pkg(ConanFile):
            name = "pkg"
            version = "1.0"
            settings = "build_type"

            def build_id(self):
                self.info_build.settings.build_type = "Any"
        """)
    tc.save({"conanfile.py": conanfile})
    tc.run("create . -s build_type=Release")
    # The Debug build reuses this build folder, because of build_id()
    build_folder = tc.created_layout().build()
    set_dirty(build_folder)
    tc.save_home({"global.conf": "core:warnings_as_errors=['*']"})

    tc.run("install --requires=pkg/1.0 -s build_type=Debug --build=missing")
    assert f"pkg/1.0: Build folder is dirty, removing it: {build_folder}" in tc.out
    assert "pkg/1.0: Package '" in tc.out
    assert not is_dirty(build_folder)


def test_dirty_package_folder():
    tc = TestClient()
    tc.save({"conanfile.py": GenConanfile("pkg", "1.0")})
    tc.run("create .")
    layout = tc.created_layout()
    set_dirty(layout.package())
    tc.save_home({"global.conf": "core:warnings_as_errors=['*']"})

    tc.run("install --requires=pkg/1.0 --build=missing")
    assert f"pkg/1.0: Package binary is corrupted, removing: {layout.reference.package_id}" \
           in tc.out
    assert "pkg/1.0: Package '" in tc.out
    assert not is_dirty(layout.package())


def test_dirty_source_folder():
    tc = TestClient()
    tc.save({"conanfile.py": GenConanfile("pkg", "1.0")})
    tc.run("create .")
    source_folder = tc.exported_layout().source()
    set_dirty(source_folder)
    tc.save_home({"global.conf": "core:warnings_as_errors=['*']"})

    tc.run("install --requires=pkg/1.0 --build=pkg/*")
    assert "pkg/1.0: Trying to remove corrupted source folder" in tc.out
    assert "pkg/1.0: Package '" in tc.out
    assert not is_dirty(source_folder)


def test_dirty_download_cache_file():
    tc = TestClient(default_server_user=True)
    download_cache = temp_folder()
    tc.save({"conanfile.py": GenConanfile("pkg", "1.0")})
    tc.run("create .")
    tc.run("upload * -r=default -c")
    tc.run("remove * -c")
    tc.save_home({"global.conf": f"core.download:download_cache={download_cache}"})
    tc.run("install --requires=pkg/1.0")  # populate the download cache
    tc.run("remove * -c")
    cached_folder = os.path.join(download_cache, "c")
    cached_file = os.path.join(cached_folder, sorted(f for f in os.listdir(cached_folder)
                                                     if not f.endswith((".dirty", ".lock")))[0])
    set_dirty(cached_file)
    tc.save_home({"global.conf": f"core.download:download_cache={download_cache}\n"
                                 "core:warnings_as_errors=['*']"})

    tc.run("install --requires=pkg/1.0")
    assert f"{cached_file} is dirty, removing it" in tc.out
    assert "pkg/1.0: Downloaded package" in tc.out
    assert not is_dirty(cached_file)


def test_dirty_upload_tgz():
    tc = TestClient(default_server_user=True)
    tc.save({"conanfile.py": GenConanfile("pkg", "1.0")})
    tc.run("create .")
    tgz = os.path.join(tc.created_layout().download_package(), "conan_package.tgz")
    save(tgz, "broken")
    set_dirty(tgz)
    tc.save_home({"global.conf": "core:warnings_as_errors=['*']"})

    tc.run("upload * -r=default -c")
    assert "Removing conan_package.tgz, marked as dirty" in tc.out
    assert "Uploading package 'pkg/1.0" in tc.out
    assert not is_dirty(tgz)
