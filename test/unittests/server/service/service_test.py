import copy
import os
import pytest

import io

from conan.internal.errors import NotFoundException, ForbiddenException
from conan.internal.model.manifest import FileTreeManifest
from conan.api.model import PkgReference
from conan.api.model import RecipeReference
from conan.internal.paths import CONANINFO, CONAN_MANIFEST
from conans.server.service.authorize import BasicAuthorizer
from conans.server.service.v2.search import SearchService
from conans.server.service.v2.service_v2 import ConanServiceV2
from conans.server.store.disk_adapter import ServerDiskAdapter
from conans.server.store.server_store import ServerStore
from conan.test.assets.genconanfile import GenConanfile
from conan.test.utils.test_files import temp_folder
from conan.internal.util.files import save, save_files


DEFAULT_REVISION = "1234"


class TestConanService:

    @pytest.fixture(autouse=True)
    def setup(self):
        self.ref = RecipeReference.loads("openssl/2.0.3@lasote/testing#%s" % DEFAULT_REVISION)

        self.pref = PkgReference(self.ref, "123123123", DEFAULT_REVISION)
        self.tmp_dir = temp_folder()

        read_perms = [("*/*@*/*", "*")]
        write_perms = [("*/*@*/*", "*")]
        authorizer = BasicAuthorizer(read_perms, write_perms)

        self.fake_url = "http://url"
        adapter = ServerDiskAdapter(self.fake_url, self.tmp_dir)
        self.server_store = ServerStore(storage_adapter=adapter)
        self.service = ConanServiceV2(authorizer, self.server_store)
        self.search_service = SearchService(authorizer, self.server_store, "lasote")

        files = {"conanfile.py": str(GenConanfile("test"))}
        save_files(self.server_store.export(self.ref), files)
        self.server_store.update_last_revision(self.ref)
        manifest = FileTreeManifest.create(self.server_store.export(self.ref))
        conan_digest_path = os.path.join(self.server_store.export(self.ref), CONAN_MANIFEST)
        save(conan_digest_path, repr(manifest))

        files = {"boost.lib": "", "boost2.lib": ""}
        save_files(self.server_store.package(self.pref), files)

    def test_search(self):
        """ check the dict is returned by get_packages_info service
        """
        # Creating and saving conans, packages, and conans.vars
        ref2 = RecipeReference("openssl", "3.0", "lasote", "stable", DEFAULT_REVISION)
        ref3 = RecipeReference("Assimp", "1.10", "fenix", "stable", DEFAULT_REVISION)
        ref4 = RecipeReference("assimpFake", "0.1", "phil", "stable", DEFAULT_REVISION)

        pref2 = PkgReference(ref2, "12345587754", DEFAULT_REVISION)
        pref3 = PkgReference(ref3, "77777777777", DEFAULT_REVISION)

        conan_vars = """
[options]
    use_Qt=%s
"""
        conan_vars1 = conan_vars % "True"
        conan_vars2 = conan_vars % "False"
        conan_vars3 = conan_vars % "True"

        save_files(self.server_store.package(self.pref), {CONANINFO: conan_vars1})
        self.server_store.update_last_package_revision(self.pref)
        save_files(self.server_store.package(pref2), {CONANINFO: conan_vars2})
        self.server_store.update_last_package_revision(pref2)
        save_files(self.server_store.package(pref3), {CONANINFO: conan_vars3})
        self.server_store.update_last_package_revision(pref3)

        save_files(self.server_store.export(ref4), {"dummy.txt": "//"})

        info = self.search_service.search()
        expected = [RecipeReference(r.name, r.version, r.user, r.channel, revision=None)
                    for r in [ref3, ref4, self.ref, ref2]]
        assert expected == info

        info = self.search_service.search(pattern="Assimp*", ignorecase=False)
        ref3_norev = copy.copy(ref3)
        ref3_norev.revision = None
        assert info == [ref3_norev]

        info = self.search_service.search_packages(ref2)
        assert info == {'12345587754': {'content': '\n[options]\n    use_Qt=False\n',
                                                }}

        info = self.search_service.search_packages(ref3)
        assert info == {'77777777777': {'content': '\n[options]\n    use_Qt=True\n'}
                                }

        info = self.search_service.search_packages(ref2, list_only=True)
        assert info == {'12345587754': {}}

        info = self.search_service.search_packages(ref3, list_only=True)
        assert info == {'77777777777': {}}

    def test_remove(self):
        ref2 = RecipeReference("OpenCV", "3.0", "lasote", "stable", DEFAULT_REVISION)
        ref3 = RecipeReference("Assimp", "1.10", "lasote", "stable", DEFAULT_REVISION)

        pref2 = PkgReference(ref2, "12345587754", DEFAULT_REVISION)
        pref3 = PkgReference(ref3, "77777777777", DEFAULT_REVISION)

        save_files(self.server_store.export(ref2), {"fake.txt": "//fake"})
        self.server_store.update_last_revision(ref2)
        save_files(self.server_store.package(pref2), {"fake.txt": "//fake"})
        self.server_store.update_last_package_revision(pref2)
        save_files(self.server_store.package(pref3), {"fake.txt": "//fake"})
        self.server_store.update_last_package_revision(pref3)

        # Delete all the conans folder
        self.service.remove_recipe(self.ref, "lasote")
        conan_path = self.server_store.base_folder(self.ref)
        assert not os.path.exists(conan_path)

        # Raise an exception
        with pytest.raises(NotFoundException):
            self.service.remove_recipe(
                              RecipeReference("Fake", "1.0", "lasote", "stable"), "lasote")

    @pytest.mark.parametrize("filename", ["../../../../../escaped.txt",
                                          "sub/../../../../../../escaped.txt",
                                          "/tmp/escaped.txt", "..", ".", "D:escaped.txt",
                                          "//srv/share/escaped.txt"])
    def test_upload_path_traversal(self, filename):
        # Server upload must never create/replace files outside the package folder
        victim = os.path.join(self.tmp_dir, "victim.txt")
        save(victim, "original")
        evil = "../" * 40 + victim.replace("\\", "/").lstrip("/")
        for name in (filename, evil):
            with pytest.raises(ForbiddenException):
                self.service.upload_recipe_file(io.BytesIO(b"REPLACED"), {}, self.ref, name, "lasote")
            with pytest.raises(ForbiddenException):
                self.service.upload_package_file(io.BytesIO(b"REPLACED"), {}, self.pref, name,
                                                 "lasote")
        with open(victim) as f:
            assert f.read() == "original"
        assert not os.path.exists(os.path.join(self.tmp_dir, "escaped.txt"))

    def test_upload_subfolder_ok(self):
        self.service.upload_recipe_file(io.BytesIO(b"hi"), {}, self.ref, "sub/file.txt", "lasote")
        assert os.path.exists(os.path.join(self.server_store.export(self.ref), "sub", "file.txt"))

    def test_upload_metadata_colon_name(self):
        # metadata file names are chosen by the user, a "a:" prefix must not be taken as a drive
        path = self.server_store.get_recipe_file_path(self.ref, "metadata/a:mylogs.txt")
        assert path.startswith(self.server_store.export(self.ref))

    def test_download_path_traversal(self):
        with pytest.raises(ForbiddenException):
            self.service.get_recipe_file(self.ref, "../../../../etc/passwd", "lasote")
        with pytest.raises(ForbiddenException):
            self.service.get_package_file(self.pref, "../../../../etc/passwd", "lasote")

    @pytest.mark.parametrize("field", ["name", "version", "user", "channel", "revision"])
    def test_reference_path_traversal(self, field):
        # name/version/user/channel/revision come from the URL, ".." is a valid bottle segment
        fields = dict(name="pkg", version="1.0", user="user", channel="testing", revision="1234")
        fields[field] = ".."
        ref = RecipeReference(**fields)
        with pytest.raises(ForbiddenException):
            self.service.upload_recipe_file(io.BytesIO(b"x"), {}, ref, "pwned.txt", "lasote")
        with pytest.raises(ForbiddenException):
            self.service.get_recipe_file(ref, "pwned.txt", "lasote")
        if field != "revision":
            ref.revision = None
            with pytest.raises(ForbiddenException):
                self.service.remove_recipe(ref, "lasote")

    @pytest.mark.parametrize("field", ["package_id", "revision"])
    def test_package_reference_path_traversal(self, field):
        values = dict(package_id="123123123", revision="1234")
        values[field] = ".."
        pref = PkgReference(self.ref, values["package_id"], values["revision"])
        with pytest.raises(ForbiddenException):
            self.service.upload_package_file(io.BytesIO(b"x"), {}, pref, "pwned.txt", "lasote")
        with pytest.raises(ForbiddenException):
            self.service.get_package_file(pref, "pwned.txt", "lasote")
