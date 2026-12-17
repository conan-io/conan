import os
import platform
from unittest.mock import MagicMock

import pytest

from conan.test.utils.mocks import ConanFileMock, RedirectedTestOutput
from conan.test.utils.test_files import temp_folder
from conan.test.utils.tools import redirect_output
from conan.tools.files import save
from conan.internal.model.cpp_info import CppInfo
from conan.internal.model.pkg_type import PackageType
from conan.api.model import RecipeReference
from conan.errors import ConanException
from conan.internal.util.files import save


@pytest.fixture
def conanfile():
    c = ConanFileMock()
    c._conan_node = MagicMock(ref=RecipeReference(""))
    return c


@pytest.mark.parametrize("lib_name, libs", [
    ("myliblin.a", ["myliblin"]),
    ("libmyliblin.a", ["myliblin"]),
    ("mylibmac.a", ["mylibmac"]),
    ("mylibwin.lib", ["mylibwin"]),
    ("libmylibwin.lib", ["libmylibwin"]),
    ("mylibwin2.if.lib", ["mylibwin2.if.lib"]),
    ("mylibwin2.if.lib", ["mylibwin2"])
])
def test_simple_deduce_locations_static(lib_name, libs, conanfile):
    folder = temp_folder()
    location = os.path.join(folder, "libdir", lib_name)
    save(location, "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = libs
    cppinfo.set_relative_base_folder(folder)

    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == location.replace("\\", "/")
    assert result.link_location is None
    assert result.type == "static-library"


def test_deduce_shared_link_locations(conanfile):
    folder = temp_folder()
    imp_location = os.path.join(folder, "libdir", "mylib.lib")
    save(imp_location, "")
    location = os.path.join(folder, "bindir", "mylib.dll")
    save(location, "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.bindirs = ["bindir"]
    cppinfo.libs = ["mylib"]
    cppinfo.set_relative_base_folder(folder)

    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == location.replace("\\", "/")
    assert result.link_location == imp_location.replace("\\", "/")
    assert result.type == "shared-library"


@pytest.mark.parametrize("lib_name, libs", [
    ("liblog4cxx.so.15.2.0", ["log4cxx"]),
    ("libapr-1.0.dylib", ["apr-1"]),
    ("libapr-1.so.0.7.4", ["apr-1"]),
    ("libgrpc++_alts.so.1.67.1", ["grpc++_alts"])
])
def test_complex_deduce_locations_shared(lib_name, libs, conanfile):
    """
    Tests real examples of shared library names in Linux/MacOS,
    e.g., log4cxx, apr-1, etc.

    Related issue: https://github.com/conan-io/conan/issues/16990
    """
    folder = temp_folder()
    location = os.path.join(folder, "libdir", lib_name)
    save(location, "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = libs
    cppinfo.set_relative_base_folder(folder)

    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == location.replace("\\", "/")
    assert result.link_location is None
    assert result.type == "shared-library"


@pytest.mark.parametrize("lib_name, dll_name, libs, pkg_name", [
    ("libcurl_imp.lib", "libcurl.dll", ["libcurl_imp"], "libcurl"),
    ("libcrypto.lib", "libcrypto-3-x64.dll", ["libcrypto"], "crypto"),
    ("libssl.lib", "libssl-3-x64.dll", ["libssl"], "ssl"),
    ("zdll.lib", "zlib1.dll", ["zdll"], "zlib"),
    ("mimalloc.dll.lib", "mimalloc.dll", ["mimalloc"], "mimalloc"),
    ("mimalloc.dll.lib", "mimalloc.dll", ["mimalloc.dll"], "mimalloc"),
])
def test_windows_shared_link_locations(lib_name, dll_name, libs, pkg_name, conanfile):
    """
    Tests real examples of shared library names in Windows,
    e.g., openssl, zlib, libcurlb, etc.
    """
    folder = temp_folder()
    imp_location = os.path.join(folder, "libdir", lib_name)
    save(imp_location, "")
    location = os.path.join(folder, "bindir", dll_name)
    save(location, "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.bindirs = ["bindir"]
    cppinfo.libs = libs
    cppinfo.set_relative_base_folder(folder)

    conanfile._conan_node.ref = RecipeReference(name=pkg_name)
    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == location.replace("\\", "/")
    assert result.link_location == imp_location.replace("\\", "/")
    assert result.type == "shared-library"


@pytest.mark.parametrize("lib_info", [
    {"charset": ["charset.lib", "charset-1.dll"],
     "iconv": ["iconv.lib", "iconv-2.dll"]},
    {"charset": ["libcharset.so.1.0.0"],
     "iconv": ["libiconv.so.2.6.1"]},
])
def test_windows_several_shared_link_locations(lib_info, conanfile):
    """
    Tests a real model as LIBICONV with several libs defined in the root component
    """
    folder = temp_folder()
    locations = {}
    is_windows = False
    for lib_name, lib_files in lib_info.items():
        imp_location = os.path.join(folder, "libdir", lib_files[0])
        save(imp_location, "")
        if len(lib_files) > 1:
            is_windows = True
            location = os.path.join(folder, "bindir", lib_files[1])
            save(location, "")
        else:
            location = imp_location  # Linux
        locations[lib_name] = (location, imp_location)

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.bindirs = ["bindir"]
    cppinfo.libs = list(lib_info.keys())
    cppinfo.set_relative_base_folder(folder)

    result = cppinfo.deduce_full_cpp_info(conanfile)
    for lib_name in lib_info:
        assert result.components[f"_{lib_name}"].location == locations[lib_name][0].replace("\\", "/")
        if is_windows:
            assert result.components[f"_{lib_name}"].link_location == locations[lib_name][1].replace("\\", "/")
        assert result.components[f"_{lib_name}"].type == "shared-library"


@pytest.mark.parametrize("lib", ["mimalloc.DLL", "mimalloc.Dll", "mimalloc.LIB", "mimalloc.dll"])
def test_lib_extension_case_insensitive(lib, conanfile):
    """
    The extension declared in cpp_info.libs is stripped regardless of its case, as some
    libraries are declared with upper case extensions like "mylib.DLL"
    """
    folder = temp_folder()
    imp_location = os.path.join(folder, "libdir", "mimalloc.lib")
    save(imp_location, "")
    location = os.path.join(folder, "bindir", "mimalloc.dll")
    save(location, "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.bindirs = ["bindir"]
    cppinfo.libs = [lib]
    cppinfo.set_relative_base_folder(folder)

    conanfile._conan_node.ref = RecipeReference(name="mimalloc")
    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == location.replace("\\", "/")
    assert result.link_location == imp_location.replace("\\", "/")
    assert result.type == "shared-library"


@pytest.mark.parametrize("lib, symlinks", [
    # symlinks == "real_file <- symlink1 <- symlink2 <- ... <- symlinkN"
    # Issue related: https://github.com/conan-io/conan/issues/17417
    ("png", "libpng16.so.16.44.0 <- libpng16.so.16 <- libpng16.so <- libpng.so")
])
@pytest.mark.skipif(platform.system() == "Windows", reason="Can't apply symlink on Windows")
def test_shared_link_locations_symlinks(lib, symlinks, conanfile):
    """
    Tests auto deduce location is not resolving symlinks by default. For instance:
        .
        ├── libpng.so -> libpng16.so  (exact match)
        ├── libpng16.so -> libpng16.so.16
        ├── libpng16.so.16 -> libpng16.so.16.44.0
        └── libpng16.so.16.44.0  (real one)


    Issues related:
        - https://github.com/conan-io/conan/issues/17417
        - https://github.com/conan-io/conan/issues/17721
    """
    folder = temp_folder()
    all_files = symlinks.split(" <- ")  # [real_one, sym1, sym2, ...]
    # Real one (first item from list)
    real_location = os.path.join(folder, "libdir", all_files.pop(0))
    save(real_location, "")
    # Symlinks
    prev_path = real_location
    for file in all_files:
        sym = os.path.join(folder, "libdir", file)
        os.symlink(prev_path, sym)
        prev_path = sym
    # Exact match and symlink (latest item from list)
    exact_match = os.path.join(folder, "libdir", all_files[-1])

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = [lib]
    cppinfo.set_relative_base_folder(folder)

    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == exact_match
    assert result.type == "shared-library"


@pytest.mark.parametrize("static", [True, False])
def test_error_if_shared_and_static_found(static, conanfile):
    folder = temp_folder()
    save(os.path.join(folder, "libdir", "libmylib.a"), "")
    save(os.path.join(folder, "libdir", "libmylib.so"), "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = ["mylib"]
    cppinfo.set_relative_base_folder(folder)
    folder = folder.replace("\\", "/")
    if static:
        conanfile.package_type = PackageType.STATIC
    result = cppinfo.deduce_full_cpp_info(conanfile)
    ext = "a" if static else "so"
    assert result.location == f"{folder}/libdir/libmylib.{ext}"
    assert result.type == (PackageType.STATIC if static else PackageType.SHARED)


def test_no_package_type_warning_if_component_type_declared(conanfile):
    """
    A component that explicitly declares its .type must not warn about the deduced type not
    matching the recipe 'package_type', e.g. a static package with an always-shared component

    Issue related: https://github.com/conan-io/conan/issues/20498
    """
    folder = temp_folder()
    save(os.path.join(folder, "libdir", "libhighs_extras.so"), "")

    cppinfo = CppInfo()
    cppinfo.components["extras"].libdirs = ["libdir"]
    cppinfo.components["extras"].libs = ["highs_extras"]
    cppinfo.components["extras"].type = "shared-library"
    cppinfo.set_relative_base_folder(folder)
    conanfile.package_type = PackageType.STATIC
    output = RedirectedTestOutput()
    with redirect_output(output):
        result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.components["extras"].type == "shared-library"
    assert "WARN: Lib highs_extras deduced as 'shared-library'" not in output


def test_error_if_component_type_declared_mismatch(conanfile):
    """
    A declared .type is enforced: if the library found is of a different type, it is an error
    """
    folder = temp_folder()
    save(os.path.join(folder, "libdir", "libmylib.so"), "")

    cppinfo = CppInfo()
    cppinfo.components["mylib"].libdirs = ["libdir"]
    cppinfo.components["mylib"].libs = ["mylib"]
    cppinfo.components["mylib"].type = "static-library"
    cppinfo.set_relative_base_folder(folder)
    with pytest.raises(ConanException) as exc:
        cppinfo.deduce_full_cpp_info(conanfile)
    assert "Incorrect deduced type 'shared-library' for library 'mylib' that declared " \
           ".type='static-library'" in str(exc.value)


def test_warning_windows_if_more_than_one_dll(conanfile):
    folder = temp_folder()
    save(os.path.join(folder, "libdir", "mylib.a"), "")
    save(os.path.join(folder, "bindir", "libx.dll"), "")
    save(os.path.join(folder, "bindir", "liby.dll"), "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.bindirs = ["bindir"]
    cppinfo.libs = ["mylib"]
    cppinfo.set_relative_base_folder(folder)
    folder = folder.replace("\\", "/")
    output = RedirectedTestOutput()  # Initialize each command
    with redirect_output(output):
        result = cppinfo.deduce_full_cpp_info(conanfile)
    assert "WARN: There were several matches for Lib mylib" in output
    assert result.location == f"{folder}/bindir/libx.dll"
    assert result.type == "shared-library"


@pytest.mark.parametrize("prefix", [True, False])
def test_multiple_matches_exact_match(prefix, conanfile):
    # If the match is perfect, do not warn
    folder = temp_folder()
    prefix = "lib" if prefix else ""
    save(os.path.join(folder, "libdir", f"{prefix}mylib.a"), "")
    save(os.path.join(folder, "libdir", f"{prefix}mylib_imp.a"), "")
    save(os.path.join(folder, "libdir", f"{prefix}mylib_other.a"), "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = ["mylib"]
    cppinfo.set_relative_base_folder(folder)
    folder = folder.replace("\\", "/")
    output = RedirectedTestOutput()  # Initialize each command
    with redirect_output(output):
        result = cppinfo.deduce_full_cpp_info(conanfile)
    assert "WARN: There were several matches for Lib mylib" not in output
    assert result.location == f"{folder}/libdir/{prefix}mylib.a"
    assert result.type == "static-library"


def test_multiple_matches_exact_match_mingw_dll_a(conanfile):
    """
    Validate .dll.a extension (MingW) used for static import libraries
    """
    folder = temp_folder()
    save(os.path.join(folder, "libdir", "libmylib.dll.a"), "")
    save(os.path.join(folder, "libdir", "libmylib_setup.dll.a"), "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = ["mylib"]
    cppinfo.set_relative_base_folder(folder)
    folder = folder.replace("\\", "/")
    output = RedirectedTestOutput()
    with redirect_output(output):
        result = cppinfo.deduce_full_cpp_info(conanfile)
    assert "WARN: There were several matches for Lib mylib" not in output
    assert result.location == f"{folder}/libdir/libmylib.dll.a"
    assert result.type == "static-library"


@pytest.mark.parametrize("lib, files, expected", [
    ("wx_gtk3u_xrc-3.3", ["libwx_gtk3u_xrc-3.3.so", "libwx_gtk3u_xrc-3.3.so.4",
                          "libwx_gtk3u_xrc-3.3.so.4.0.0"], "libwx_gtk3u_xrc-3.3.so"),
    ("wx_gtk3u_xrc-3.3.so", ["libwx_gtk3u_xrc-3.3.so", "libwx_gtk3u_xrc-3.3.so.4"],
     "libwx_gtk3u_xrc-3.3.so"),
    ("mylib-1.2", ["libmylib-1.2.dylib", "libmylib-1.2.1.dylib"], "libmylib-1.2.dylib"),
    ("mylib-1.2", ["libmylib-1.2.a", "libmylib-1.2.1.a"], "libmylib-1.2.a"),
])
def test_lib_name_with_dots_no_ambiguity_warning(lib, files, expected, conanfile):
    """
    A dot in the library name (like the version in "mylib-1.2") is not a file extension,
    so it must not be stripped, otherwise there are spurious "several matches" warnings
    """
    folder = temp_folder()
    for f in files:
        save(os.path.join(folder, "libdir", f), "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = [lib]
    cppinfo.set_relative_base_folder(folder)
    folder = folder.replace("\\", "/")
    output = RedirectedTestOutput()
    with redirect_output(output):
        result = cppinfo.deduce_full_cpp_info(conanfile)
    assert "several matches" not in output
    assert result.location == f"{folder}/libdir/{expected}"


@pytest.mark.parametrize("lib_name, libs", [
    ("harfbuzz", ["harfbuzz-icu.lib", "harfbuzz.lib"]),
])
def test_several_libs_and_exact_match(lib_name, libs, conanfile):
    """
    Testing that we're keeping the exact match at first instead the similar one

    Issue related: https://github.com/conan-io/conan/issues/17974
    """
    folder = temp_folder()
    for lib in libs:
        save(os.path.join(folder, "libdir", lib), "")

    cppinfo = CppInfo()
    cppinfo.libdirs = ["libdir"]
    cppinfo.libs = [lib_name]
    cppinfo.set_relative_base_folder(folder)
    folder = folder.replace("\\", "/")
    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location == f"{folder}/libdir/{lib_name}.lib"
    assert result.type == "static-library"


def test_sources(conanfile):
    folder = temp_folder()
    save(os.path.join(folder, "src", "mylib.cpp"), "")
    cppinfo = CppInfo()
    cppinfo.sources = ["src/mylib.cpp"]
    cppinfo.set_relative_base_folder(folder)
    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.location is None
    assert result.type == "header-library"


def test_component_several_libs_requires(conanfile):
    """
    Each lib of a component that declares several libs gets the requires and the system_libs
    of that component, so they are linked after every lib
    """
    folder = temp_folder()
    save(os.path.join(folder, "lib", "liba.a"), "")
    save(os.path.join(folder, "lib", "libb.a"), "")

    cppinfo = CppInfo()
    cppinfo.components["core"].libdirs = ["lib"]
    cppinfo.components["core"].libs = ["a", "b"]
    cppinfo.components["core"].requires = ["dep::dep"]
    cppinfo.components["core"].system_libs = ["m"]
    cppinfo.set_relative_base_folder(folder)

    result = cppinfo.deduce_full_cpp_info(conanfile)
    assert result.components["core"].requires == ["dep::dep", "_core_a", "_core_b"]
    assert result.components["core"].system_libs == ["m"]
    for lib in ("a", "b"):
        assert result.components[f"_core_{lib}"].libs == [lib]
        assert result.components[f"_core_{lib}"].requires == ["dep::dep"]
        assert result.components[f"_core_{lib}"].system_libs == ["m"]
    assert cppinfo.components["core"].requires == ["dep::dep"]
