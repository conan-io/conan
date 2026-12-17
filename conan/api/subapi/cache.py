import json
import os
import tarfile
import tempfile

from conan.api.model import PackagesList, ListPattern
from conan.api.output import ConanOutput
from conan.internal.api.uploader import compress_files, get_compress_level
from conan.internal.cache.cache import PkgCache
from conan.internal.cache.conan_reference_layout import (EXPORT_SRC_FOLDER, EXPORT_FOLDER,
                                                         SRC_FOLDER, METADATA,
                                                         DOWNLOAD_EXPORT_FOLDER)
from conan.internal.cache.home_paths import HomePaths
from conan.internal.cache.integrity_check import IntegrityChecker
from conan.internal.paths import COMPRESSIONS
from conan.internal.rest.download_cache import DownloadCache
from conan.errors import ConanException
from conan.api.model import PkgReference
from conan.api.model import RecipeReference
from conan.internal.api.uploader import PackagePreparator
from conan.internal.rest.pkg_sign import PkgSignaturesPlugin
from conan.internal.util.dates import revision_timestamp_now
from conan.internal.util.files import rmdir, mkdir, remove, save, is_dirty


class CacheAPI:
    """ This CacheAPI is used to interact with the packages storage cache

    Note that the Conan packages cache is exclusively **read-only** for user code. Only Conan
    can write or modify the folders and files in the Conan cache. In general, when a method
    returns a folder, it is mostly for debugging purposes and read-only access, but never to
    modify the contents of the cache.
    """

    def __init__(self, conan_api, api_helpers):
        self._conan_api = conan_api
        self._api_helpers = api_helpers

    def export_path(self, ref: RecipeReference):
        """Returns the path of the recipe conanfile and exported files in the Conan cache

        This folder is exclusively for **read-only** access, typically for debugging purposes,
        it is completely forbidden to modify any of its contents.

        :param ref: RecipeReference. If it includes recipe revision, that exact revision will be
            returned, if it doesn't include recipe revision, it will return the latest revision one.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """

        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        ref = _resolve_latest_ref(cache, ref)
        ref_layout = cache.recipe_layout(ref)
        return _check_folder_existence(ref, "export", ref_layout.export())

    def recipe_metadata_path(self, ref: RecipeReference):
        """Returns the path of the recipe metadata files in the Conan cache

        Exceptionally, adding or modifying the files within this folder is allowed, as
        the metadata files are not taken into account into the computation of the recipe hash
        (recipe revision).

        :param ref: RecipeReference. If it includes recipe revision, that exact revision will be
            returned, if it doesn't include recipe revision, it will return the latest revision one.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        ref = _resolve_latest_ref(cache, ref)
        ref_layout = cache.recipe_layout(ref)
        return _check_folder_existence(ref, "metadata", ref_layout.metadata())

    def export_source_path(self, ref: RecipeReference):
        """Returns the path of the exported sources in the Conan cache

        Note that the exported sources only exist in the cache when the package has been created
        locally or built from source.

        This folder is exclusively for **read-only** access, typically for debugging purposes,
        it is completely forbidden to modify any of its contents.

        :param ref: RecipeReference. If it includes recipe revision, that exact revision will be
            returned, if it doesn't include recipe revision, it will return the latest revision one.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        ref = _resolve_latest_ref(cache, ref)
        ref_layout = cache.recipe_layout(ref)
        return _check_folder_existence(ref, "export_sources", ref_layout.export_sources())

    def source_path(self, ref: RecipeReference):
        """Returns the path of the temporary source folder in the Conan cache

        Note that the source folder only exist in the cache when the package has been created
        locally or built from source.

        This folder is exclusively for **read-only** access, typically for debugging purposes,
        it is completely forbidden to modify any of its contents.

        :param ref: RecipeReference. If it includes recipe revision, that exact revision will be
            returned, if it doesn't include recipe revision, it will return the latest revision one.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        ref = _resolve_latest_ref(cache, ref)
        ref_layout = cache.recipe_layout(ref)
        return _check_folder_existence(ref, "source", ref_layout.source())

    def build_path(self, pref: PkgReference):
        """Returns the path of the temporary build folder in the Conan cache

        Note that the build folder only exist in the cache when the package has been created
        locally or built from source.

        This folder is exclusively for **read-only** access, typically for debugging purposes,
        it is completely forbidden to modify any of its contents.

        :param pref: PkgReference. If it includes recipe revision, that exact revision will be
           returned, if it doesn't include recipe revision, it will return the latest revision one.
           Exactly same behavior for the package revision.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        pref = _resolve_latest_pref(cache, pref)
        ref_layout = cache.pkg_layout(pref)
        return _check_folder_existence(pref, "build", ref_layout.build())

    def package_metadata_path(self, pref: PkgReference):
        """Returns the path of the package metadata folder in the Conan cache

        Exceptionally, adding or modifying the files within this folder is allowed, as
        the metadata files are not taken into account into the computation of the package hash
        (package revision).

        :param pref: PkgReference. If it includes recipe revision, that exact revision will be
            returned, if it doesn't include recipe revision, it will return the latest revision one.
            Exactly same behavior for the package revision.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        pref = _resolve_latest_pref(cache, pref)
        ref_layout = cache.pkg_layout(pref)
        return _check_folder_existence(pref, "metadata", ref_layout.metadata())

    def package_path(self, pref: PkgReference):
        """Returns the path of the package folder in the Conan cache

        If the recipe implements the :ref:`finalize() <reference_conanfile_methods_finalize>`
        method and it has already been executed, the path of the finalized folder is returned
        instead. If that ``finalize()`` failed or was interrupted, its folder is still returned,
        with a warning, as its contents can be incomplete. The next install will remove it and
        run ``finalize()`` again.

        This folder is exclusively for **read-only** access, typically for debugging purposes,
        it is completely forbidden to modify any of its contents.

        :param pref: PkgReference. If it includes recipe revision, that exact revision will be
           returned, if it doesn't include recipe revision, it will return the latest revision one.
           Exactly same behavior for the package revision.
        :return: path to the folder, as a string
        :raises: ConanException if the folder doesn't exist
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        pref = _resolve_latest_pref(cache, pref)
        ref_layout = cache.pkg_layout(pref)
        finalize_folder = ref_layout.finalize()
        if os.path.exists(finalize_folder):
            if is_dirty(finalize_folder):
                ConanOutput().warning(f"{pref}: finalize() failed or was interrupted, its folder "
                                      f"can be incomplete: {finalize_folder}. The next install "
                                      "will remove it and run finalize() again", warn_tag="risk")
            return finalize_folder
        return _check_folder_existence(pref, "package", ref_layout.package())

    def check_integrity(self, package_list, return_pkg_list=False):
        """
        Check if the recipes and packages are corrupted

        :param package_list: PackagesList to check
        :param return_pkg_list: If True, return a PackagesList with corrupted artifacts
        :return: PackagesList with corrupted artifacts if return_pkg_list is True
        :raises: ConanException if there are corrupted artifacts and return_pkg_list is False
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        checker = IntegrityChecker(cache)
        corrupted_pkg_list = checker.check(package_list)
        if return_pkg_list:
            return corrupted_pkg_list
        if corrupted_pkg_list:
            raise ConanException("There are corrupted artifacts, check the error logs")

    def sign(self, package_list):
        """Sign packages with the package signing plugin"""
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        pkg_signer = PkgSignaturesPlugin(cache, self._conan_api.home_folder)
        if not pkg_signer.is_sign_configured:
            raise ConanException(
                "The sign() function in the package sign plugin is not defined. For more "
                "information on how to configure the plugin, please read the documentation at "
                "https://docs.conan.io/2/reference/extensions/package_signing.html.")

        loader = self._api_helpers.loader
        preparator = PackagePreparator(loader, self._api_helpers.cache,
                                       self._api_helpers.remote_manager,
                                       self._api_helpers.global_conf)
        # Some packages can have missing sources/exports_sources
        enabled_remotes = self._conan_api.remotes.list()
        preparator.prepare(package_list, enabled_remotes, None, force=True)

        for rref, packages in package_list.items():
            recipe_bundle = package_list.recipe_dict(rref)
            rref_folder = cache.recipe_layout(rref).download_export()
            try:
                pkg_signer.sign_pkg(rref, recipe_bundle.get("files", {}), rref_folder)
            except Exception as e:
                recipe_bundle["pkgsign_error"] = str(e)
            for pref in packages:
                pkg_bundle = package_list.package_dict(pref)
                if pkg_bundle:
                    pref_folder = cache.pkg_layout(pref).download_package()
                    try:
                        pkg_signer.sign_pkg(pref, pkg_bundle.get("files", {}), pref_folder)
                    except Exception as e:
                        pkg_bundle["pkgsign_error"] = str(e)
        return package_list

    def verify(self, package_list):
        """Verify packages with the package signing plugin"""
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        pkg_signer = PkgSignaturesPlugin(cache, self._conan_api.home_folder)
        if not pkg_signer.is_verify_configured:
            raise ConanException(
                "The verify() function in the package sign plugin is not defined. For more "
                "information on how to configure the plugin, please read the documentation at "
                "https://docs.conan.io/2/reference/extensions/package_signing.html.")

        for rref, packages in package_list.items():
            recipe_bundle = package_list.recipe_dict(rref)
            layout = cache.recipe_layout(rref)
            rref_folder = layout.download_export()
            files = {file: os.path.join(rref_folder, file) for file in
                     sorted(os.listdir(rref_folder)) if not file.startswith(METADATA)}
            recipe_bundle["files"] = files
            try:
                pkg_signer.verify(rref, rref_folder, layout.metadata(), files)
            except Exception as e:
                recipe_bundle["pkgsign_error"] = str(e)
            for pref in packages:
                pkg_bundle = package_list.package_dict(pref)
                if pkg_bundle:
                    layout = cache.pkg_layout(pref)
                    pref_folder = layout.download_package()
                    files = {file: os.path.join(pref_folder, file) for file in
                             sorted(os.listdir(pref_folder)) if not file.startswith(METADATA)}
                    pkg_bundle["files"] = files
                    try:
                        pkg_signer.verify(pref, pref_folder, layout.metadata(), files)
                    except Exception as e:
                        pkg_bundle["pkgsign_error"] = str(e)
        return package_list

    def clean(self, package_list=None, source=True, build=True, download=True, temp=True,
              backup_sources=False) -> None:
        """
        Remove non critical folders from the cache, like source, build and download (.tgz store)
        folders.

        :param package_list: the package list that should be cleaned. If ``None``, the whole cache
            is cleaned, and with ``backup_sources`` all the backup sources files are removed,
            including the ones that do not belong to any recipe in the cache
        :param source: boolean, remove the "source" folder if True
        :param build: boolean, remove the "build" folder if True
        :param download: boolean, remove the "download (.tgz)" folder if True
        :param temp: boolean, remove the temporary folders
        :param backup_sources: boolean, remove the backup sources files if True. If a
            ``package_list`` is given, only the ones downloaded by its recipes
        :return:
        """

        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        if temp:
            rmdir(cache.temp_folder)
            rmdir(cache.git_clones_folder)  # git-source clones are scratch space too
            # Clean those build folders that didn't succeed to create a package and wont be in DB
            builds_folder = cache.builds_folder
            if os.path.isdir(builds_folder):
                ConanOutput().verbose(f"Cleaning temporary folders")
                for subdir in os.listdir(builds_folder):
                    folder = os.path.join(builds_folder, subdir)
                    manifest = os.path.join(folder, "p", "conanmanifest.txt")
                    info = os.path.join(folder, "p", "conaninfo.txt")
                    if not os.path.exists(manifest) or not os.path.exists(info):
                        rmdir(folder)

        if backup_sources:
            # Without package_list, there is no filtering: all the backup sources are removed
            backup_files = self._conan_api.cache.get_backup_sources(package_list, exclude=False,
                                                                    only_upload=False)
            ConanOutput().verbose(f"Cleaning {len(backup_files)} backup sources")
            for f in backup_files:
                remove(f)

        if package_list is None:
            package_list = self._conan_api.list.select(ListPattern("*", rrev="*", package_id="*",
                                                                   prev="*"))
        for ref, packages in package_list.items():
            ConanOutput(ref.repr_notime()).verbose("Cleaning recipe cache contents")
            ref_layout = cache.recipe_layout(ref)
            if source:
                rmdir(ref_layout.source())
            if download:
                rmdir(ref_layout.download_export())
            for pref in packages:
                ConanOutput(pref).verbose("Cleaning package cache contents")
                pref_layout = cache.pkg_layout(pref)
                if build:
                    rmdir(pref_layout.build())
                    # It is important to remove the "build_id" identifier if build-folder is removed
                    cache.remove_build_id(pref)
                if download:
                    rmdir(pref_layout.download_package())

    def save(self, package_list: PackagesList, path, no_source=False) -> None:
        """Create a compressed archive with recipes and packages from the Conan cache that
        can be later restored in another cache.

        Do not manipulate the contents of the resulting archive, as it also contains metadata,
        and modifying the contents would be equivalent to modify the Conan package cache, which
        is forbidden.

        :param package_list: PackagesList containing the recipes and packages to add
           to the compressed archive
        :param path: The archive file to generate. Based on the extension of the file, different
           compression formats can be used (.tgz, .txz and .tzst, the latter only for Python>=3.14).
        :param no_source: If True, the source folders in the cache will not be added to the archive.
        :return:
        """
        global_conf = self._api_helpers.global_conf
        cache = PkgCache(self._conan_api.cache_folder, global_conf)
        cache_folder = cache.store  # Note, this is not the home, but the actual package cache
        out = ConanOutput()
        mkdir(os.path.dirname(path))
        tgz_name = os.path.basename(path)
        compressformat = next((e for e in COMPRESSIONS if tgz_name.endswith(e)), None)
        if not compressformat:
            raise ConanException(f"Unsupported compression format for {tgz_name}")
        compresslevel = get_compress_level(compressformat, global_conf)
        tar_files: dict[str, str] = {}  # {path_in_tar: abs_path}

        for ref, packages in package_list.items():
            ref_layout = cache.recipe_layout(ref)
            recipe_folder = os.path.relpath(ref_layout.base_folder, cache_folder)
            recipe_folder = recipe_folder.replace("\\", "/")  # make win paths portable
            ref_bundle = package_list.recipe_dict(ref)
            ref_bundle["recipe_folder"] = recipe_folder
            out.info(f"Saving {ref}: {recipe_folder}")
            # Package only selected folders, not DOWNLOAD one
            for f in (EXPORT_FOLDER, EXPORT_SRC_FOLDER, SRC_FOLDER):
                if f == SRC_FOLDER and no_source:
                    continue
                cachepath = os.path.join(cache_folder, recipe_folder, f)
                if os.path.exists(cachepath):
                    tar_files[f"{recipe_folder}/{f}"] = cachepath
            cachepath = os.path.join(cache_folder, recipe_folder, DOWNLOAD_EXPORT_FOLDER, METADATA)
            if os.path.exists(cachepath):
                tar_files[f"{recipe_folder}/{DOWNLOAD_EXPORT_FOLDER}/{METADATA}"] = cachepath

            for pref in packages:
                pref_layout = cache.pkg_layout(pref)
                pkg_folder = pref_layout.package()
                folder = os.path.relpath(pkg_folder, cache_folder)
                folder = folder.replace("\\", "/")  # make win paths portable
                pkg_dict = package_list.package_dict(pref)
                pkg_dict["package_folder"] = folder
                out.info(f"Saving {pref}: {folder}")
                tar_files[folder] = os.path.join(cache_folder, folder)

                if os.path.exists(pref_layout.metadata()):
                    metadata_folder = os.path.relpath(pref_layout.metadata(), cache_folder)
                    metadata_folder = metadata_folder.replace("\\", "/")  # make paths portable
                    pkg_dict["metadata_folder"] = metadata_folder
                    out.info(f"Saving {pref} metadata: {metadata_folder}")
                    tar_files[metadata_folder] = os.path.join(cache_folder, metadata_folder)

        # Create a temporary file in order to reuse compress_files functionality
        serialized = json.dumps(package_list.serialize(), indent=2)
        pkglist_path = os.path.join(tempfile.gettempdir(), "pkglist.json")
        save(pkglist_path, serialized)
        tar_files["pkglist.json"] = pkglist_path
        compress_files(tar_files, tgz_name, os.path.dirname(path), compresslevel, recursive=True)
        remove(pkglist_path)
        ConanOutput().success(f"Created cache save file: {path}")

    def restore(self, path) -> PackagesList:
        """Restore a compressed archive with recipes and packages previously saved from another
        Conan cache into the currently active Conan cache.

        The recipes and packages already in this cache are replaced by the ones in the archive.
        Metadata is extracted over the existing one. If the restore fails, some recipes or
        packages can be incomplete. Restoring again replaces them.

        :param path: The archive file to restore. Based on the extension of the file, different
           compression formats can be used (.tgz, .txz and .tzst, the latter only for Python>=3.14).
        :return: a PackageLists with the recipes and packages that have been restored to the cache
        """
        if not os.path.isfile(path):
            raise ConanException(f"Restore archive doesn't exist in {path}")

        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        cache_folder = cache.store  # Note, this is not the home, but the actual package cache

        with open(path, mode='rb') as file_handler:
            the_tar = tarfile.open(fileobj=file_handler)
            fileobj = the_tar.extractfile("pkglist.json")
            pkglist = fileobj.read()
            the_tar.extraction_filter = (lambda member, _: member)  # fully_trusted (Py 3.14)

            # The DB is updated first, to extract every folder directly in its final location
            out = ConanOutput()
            package_list = PackagesList.deserialize(json.loads(pkglist))
            folders = {}  # {folder in the archive: destination folder in this cache}
            metadata = set()  # The folders in the archive that are metadata
            for ref, packages in package_list.items():
                ref_bundle = package_list.recipe_dict(ref)
                ref.timestamp = revision_timestamp_now()
                ref_bundle["timestamp"] = ref.timestamp
                try:
                    recipe_layout = cache.recipe_layout(ref)
                except ConanException:
                    recipe_layout = cache.create_ref_layout(ref)  # new DB folder entry
                    recipe_layout.remove()  # Not in the DB, existing contents are leftovers
                recipe_folder = ref_bundle["recipe_folder"]
                rel_path = os.path.relpath(recipe_layout.base_folder, cache_folder)
                rel_path = rel_path.replace("\\", "/")
                # In the case of recipes, they are always "in place", so just checking it
                assert rel_path == recipe_folder, f"{rel_path}!={recipe_folder}"
                out.info(f"Restore: {ref} in {recipe_folder}")
                for f in (EXPORT_FOLDER, EXPORT_SRC_FOLDER, SRC_FOLDER):
                    folders[f"{recipe_folder}/{f}"] = os.path.join(recipe_layout.base_folder, f)
                metadata_folder = f"{recipe_folder}/{DOWNLOAD_EXPORT_FOLDER}/{METADATA}"
                folders[metadata_folder] = recipe_layout.metadata()
                metadata.add(metadata_folder)
                for pref in packages:
                    pref.timestamp = revision_timestamp_now()
                    pref_bundle = package_list.package_dict(pref)
                    pref_bundle["timestamp"] = pref.timestamp
                    try:
                        pkg_layout = cache.pkg_layout(pref)
                    except ConanException:
                        pkg_layout = cache.create_pkg_layout(pref)  # DB Folder entry
                        pkg_layout.remove()  # Not in the DB, existing contents are leftovers
                    unzipped_pkg_folder = pref_bundle["package_folder"]
                    out.info(f"Restore: {pref} in {unzipped_pkg_folder}")
                    folders[unzipped_pkg_folder] = pkg_layout.package()
                    db_pkg_folder = os.path.relpath(pkg_layout.package(), cache_folder)
                    pref_bundle["package_folder"] = db_pkg_folder.replace("\\", "/")
                    unzipped_metadata_folder = pref_bundle.get("metadata_folder")
                    if unzipped_metadata_folder:
                        out.info(f"Restore: {pref} metadata in {unzipped_metadata_folder}")
                        folders[unzipped_metadata_folder] = pkg_layout.metadata()
                        metadata.add(unzipped_metadata_folder)
                        db_metadata_folder = os.path.relpath(pkg_layout.metadata(), cache_folder)
                        pref_bundle["metadata_folder"] = db_metadata_folder.replace("\\", "/")

            _extract(the_tar, folders, metadata)
            the_tar.close()

        return package_list

    def reuse_binaries(self, ref: RecipeReference, from_revision=None) -> PackagesList:
        """Copy the binaries of another recipe revision of the same reference into the target
        recipe revision, in the local cache. It is a explicit way to say "this new recipe revision
        is binary-compatible with the previous one", Conan does not check that assertion.

        The package_id and the package revision are kept, and each copy is a fully independent
        folder. Package_ids for which the target revision already has any binary are skipped,
        so existing binaries are never shadowed.

        :param ref: RecipeReference of the target. If it doesn't contain a revision, the
           latest revision in the cache will be used
        :param from_revision: Recipe revision to copy the binaries from. If not defined, it will
           be the revision immediately before the target one in the cache (ordered by the local
           timestamps, as there is no global ordering of revisions)
        :return: a PackagesList with the new binaries added to the target revision
        """
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        out = ConanOutput()

        if ref.revision is None:
            target = cache.get_latest_recipe_revision(ref)
        else:
            target = cache.recipe_layout(ref).reference

        if from_revision is None:
            no_rev = RecipeReference(target.name, target.version, target.user, target.channel)
            revisions = cache.get_recipe_revisions(no_rev)  # Newest first
            idx = [r.revision for r in revisions].index(target.revision)
            if idx + 1 >= len(revisions):
                raise ConanException(f"There is no previous revision of "
                                     f"'{target.repr_notime()}' in the cache to copy "
                                     f"binaries from. Use '--from-revision' to define it")
            source = revisions[idx + 1]
        else:
            if from_revision == target.revision:
                raise ConanException("The source and target recipe revisions are the same: "
                                     f"{target.repr_notime()}")
            source = cache.recipe_layout(RecipeReference(target.name, target.version, target.user,
                                                         target.channel, from_revision)).reference

        out.info(f"Copying binaries from {source.repr_notime()} to {target.repr_notime()}")
        result = PackagesList()
        result.add_ref(target)
        copied, skipped_existing, skipped_dirty = 0, 0, 0
        # The latest prev of each package_id in the source revision
        for src_pref in cache.get_package_references(source, only_latest_prev=True):
            if cache.exists_prev(PkgReference(target, src_pref.package_id)):
                out.info(f"Skipped {src_pref.package_id}: {target.repr_notime()} already "
                         "has a binary for it")
                skipped_existing += 1
                continue
            src_layout = cache.pkg_layout(src_pref)
            if src_layout.package_is_dirty():
                out.warning(f"Skipped {src_pref.repr_notime()}: the package is dirty")
                skipped_dirty += 1
                continue
            result.add_pref(cache.copy_pkg_layout(src_layout, target))
            out.info(f"Copied {src_pref.package_id}#{src_pref.revision}")
            copied += 1
        out.success(f"Reused binaries: {copied} copied, {skipped_existing} already existing, "
                    f"{skipped_dirty} dirty. Conan assumes that the changes from "
                    f"{source.repr_notime()} to {target.repr_notime()} don't affect the binaries")
        return result

    def get_backup_sources(self, package_list=None, exclude=True, only_upload=True):
        """Get list of backup source files currently present in the cache,
        either all of them if no argument, or filtered by those belonging to the references
        in the package_list

        :param package_list: a PackagesList object to filter backup files from (The files should
          have been downloaded form any of the references in the package_list)
        :param exclude: if True, exclude the sources that come from URLs present the
          core.sources:exclude_urls global conf
        :param only_upload: if True, only take into account the recipes and packages of the
          package_list that are set to be uploaded. Not used if no package_list is given
        :return: A list with the paths of the backup source files and their associated json files
        """
        config = self._api_helpers.global_conf
        download_cache_path = config.get("core.sources:download_cache")
        download_cache_path = download_cache_path or HomePaths(
            self._conan_api.cache_folder).default_sources_backup_folder
        excluded_urls = config.get("core.sources:exclude_urls",
                                   check_type=list, default=[]) if exclude else []
        download_cache = DownloadCache(download_cache_path)
        return download_cache.get_backup_sources_files(excluded_urls, package_list, only_upload)

    def path_to_ref(self, path):
        # This method is explicitly not publicly documented, as mostly a command helper for
        # debugging, it shouldn't be used in any real API usage
        cache = PkgCache(self._conan_api.cache_folder, self._api_helpers.global_conf)
        result = cache.path_to_ref(path)
        if result is None:
            base, folder = os.path.split(path)
            result = cache.path_to_ref(base)
        return result


def _extract(the_tar, folders, metadata):
    """ Extract every archive folder directly in its destination folder in this cache, replacing
    the existing one, except metadata, which is extracted over it. Members that don't belong to
    any of them, like "pkglist.json", are not extracted
    """
    groups = {}  # {folder in the archive: [members]}
    for member in the_tar.getmembers():
        parts = member.name.split("/")
        for i in range(1, len(parts) + 1):
            folder = "/".join(parts[:i])
            if folder in folders:
                if member.islnk() and member.linkname.startswith(folder + "/"):
                    member.linkname = member.linkname[len(folder) + 1:]
                member.name = "/".join(parts[i:]) or "."
                groups.setdefault(folder, []).append(member)
                break
    for folder, members in groups.items():
        if folder not in metadata:
            rmdir(folders[folder])  # Removing first, overwriting read-only files would fail
        the_tar.extractall(path=folders[folder], members=members)


def _resolve_latest_ref(cache, ref):
    if ref.revision is None or ref.revision == "latest":
        ref.revision = None
        ref = cache.get_latest_recipe_revision(ref)
    return ref


def _resolve_latest_pref(cache, pref):
    pref.ref = _resolve_latest_ref(cache, pref.ref)
    if pref.revision is None or pref.revision == "latest":
        pref.revision = None
        pref = cache.get_latest_package_revision(pref)
    return pref


def _check_folder_existence(ref, folder_name, folder_path):
    if not os.path.exists(folder_path):
        raise ConanException(f"'{folder_name}' folder does not exist for the reference {ref}")
    return folder_path
