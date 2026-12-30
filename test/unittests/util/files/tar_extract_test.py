import os
import platform
import tarfile
from unittest.mock import patch

import pytest

from conan.internal.api.uploader import gzopen_without_timestamps
from conan.test.utils.test_files import temp_folder
from conan.internal.util.files import tar_extract, save, gather_files, chdir


class TestTarExtract:

    @pytest.fixture
    def setup_files(self):
        tmp_folder = temp_folder()
        with chdir(tmp_folder):
            # Create a couple of files
            ori_files_dir = os.path.join(tmp_folder, "ori")
            file1 = os.path.join(ori_files_dir, "file1")
            file2 = os.path.join(ori_files_dir, "folder", "file2")
            save(file1, "")
            save(file2, "")

            # Create a tar.gz file with the above files
            tgz_file = os.path.join(tmp_folder, "file.tar.gz")
            with open(tgz_file, "wb") as tgz_handle:
                tgz = gzopen_without_timestamps("name", fileobj=tgz_handle)

                files, _ = gather_files(ori_files_dir)
                for filename, abs_path in files.items():
                    info = tarfile.TarInfo(name=filename)
                    with open(file1, 'rb') as file_handler:
                        tgz.addfile(tarinfo=info, fileobj=file_handler)
                tgz.close()
        return tmp_folder, tgz_file

    @pytest.mark.skipif(platform.system() == "Windows", reason="Requires Linux or Mac")
    def test_link_folder(self, setup_files):
        # If there is a linked folder in the current directory that matches one file in the tar.
        # https://github.com/conan-io/conan/issues/4959
        tmp_folder, tgz_file = setup_files

        # Once unpackaged, this is the content of the destination directory
        def check_files(dest_dir):
            d = sorted(os.listdir(dest_dir))
            assert d == ["file1", "folder"]
            d_folder = os.listdir(os.path.join(dest_dir, "folder"))
            assert d_folder == ["file2"]

        working_dir = temp_folder()
        with chdir(working_dir):
            # Unpack and check
            destination_dir = os.path.join(tmp_folder, "dest")
            with open(tgz_file, 'rb') as file_handler:
                tar_extract(file_handler, destination_dir)
            check_files(destination_dir)

            # Unpack and check (now we have a symlinked local folder)
            os.symlink(temp_folder(), "folder")
            destination_dir = os.path.join(tmp_folder, "dest2")
            with open(tgz_file, 'rb') as file_handler:
                tar_extract(file_handler, destination_dir)
            check_files(destination_dir)

    @pytest.mark.skipif(platform.system() == "Windows", reason="Requires Linux or Mac")
    @pytest.mark.skipif(not hasattr(tarfile, "data_filter"), reason="Requires PEP 706")
    def test_ignore_owner_as_root(self):
        # Running as root, the files must belong to the current user, not to the uid/gid that
        # the packager had, but the permissions must be kept
        tmp_folder = temp_folder()
        tgz_file = os.path.join(tmp_folder, "file.tar.gz")
        with tarfile.open(tgz_file, "w:gz") as tgz:
            for name, type_, mode in (("folder", tarfile.DIRTYPE, 0o755),
                                      ("folder/file", tarfile.REGTYPE, 0o775),
                                      ("folder/link", tarfile.SYMTYPE, 0o777)):
                info = tarfile.TarInfo(name)
                info.type = type_
                info.mode = mode
                info.linkname = "file" if type_ == tarfile.SYMTYPE else ""
                info.uid = info.gid = 1008
                info.uname = info.gname = "root"  # names have priority over ids if they exist
                tgz.addfile(info)

        dest = os.path.join(tmp_folder, "dest")
        with patch("os.geteuid", return_value=0), patch("os.chown") as chown, \
                patch("os.lchown") as lchown, open(tgz_file, "rb") as file_handler:
            tar_extract(file_handler, dest)

        owners = {call[0][1:] for call in chown.call_args_list + lchown.call_args_list}
        assert owners <= {(-1, -1)}  # -1 leaves the owner unchanged
        assert os.stat(os.path.join(dest, "folder", "file")).st_mode & 0o777 == 0o775
        assert os.readlink(os.path.join(dest, "folder", "link")) == "file"
