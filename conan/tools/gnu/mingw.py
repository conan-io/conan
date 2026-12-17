def is_mingw(conanfile, build_context=False):
    """
    Validate if the current compiler is a MinGW toolchain (host context by default).

    A MinGW toolchain is detected by the following Conan settings:

    - ``os == "Windows"`` (a non-Windows host is never MinGW)
    - ``os.subsystem != "cygwin"`` (Cygwin uses a POSIX layer, not MinGW)
    - ``compiler == "gcc"`` (matches the canonical ConanCenter ``_is_mingw`` check;
      Windows ``clang`` / MSYS2 Clang environments and ``clang-cl`` return ``False``)

    :param conanfile: ``< ConanFile object >`` The current recipe object. Always use ``self``.
    :param build_context: If True, will use the settings from the build context, not host ones.
    :return: ``bool`` True if the selected context targets a MinGW toolchain, otherwise False.
    """
    settings = conanfile.settings_build if build_context else conanfile.settings
    if settings.get_safe("os") != "Windows":
        return False
    if settings.get_safe("os.subsystem") == "cygwin":
        return False
    return settings.get_safe("compiler") == "gcc"
