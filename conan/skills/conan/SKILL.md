---
name: conan
description: Conan 2, the C and C++ package manager. Use when a project has a conanfile.txt or conanfile.py, before running conan commands, and when creating a C or C++ project that uses libraries, or adding libraries to one, such as one built with CMake, Meson, MSBuild or Autotools, even if the user does not name a package manager, unless the project already uses another one. Covers conan install with CMakeDeps and CMakeToolchain, CMake presets, profiles, options such as shared libraries, lockfiles, finding versions and prebuilt binaries in ConanCenter, fixing errors such as a missing default profile or a missing prebuilt package, replacing Conan 1 syntax (from conans import, generators = cmake, conanbuildinfo.cmake), creating packages with conan create and test_package, and cross-building.
---

# Conan 2

Check any argument that this skill does not show with the `-h` option of its command.

Read a reference when the task needs it:

- [references/recipes.md](references/recipes.md): writing a `conanfile.py` that creates a package, `conan create`, `test_package` and uploading packages.
- [references/cross-building.md](references/cross-building.md): building for another OS or architecture, such as Android or Linux on ARM.
- [references/conan1-migration.md](references/conan1-migration.md): Conan 1 syntax, found in older projects and examples online, which fails in Conan 2.

For anything else, read the documentation index at https://docs.conan.io/2/llms.txt. It documents the latest Conan release, which can be newer than the installed one.

## Before the first command

1. Check the version with `conan --version`. This skill needs Conan 2.5 or later, and marks the features that need a newer one. If the installed Conan is older, ask the user before upgrading it, because upgrading from Conan 1 also means migrating the project. Otherwise, do not upgrade it.
2. If Conan is missing, install the version that the project pins, in its virtual environment if it has one. If there is no pin, use `pipx install conan` or `uv tool install conan`. If neither is available, create a virtual environment with `python3 -m venv` and run `pip install conan` in it.
3. Run `conan profile detect --exist-ok`. It creates the default profile from the compiler of the machine, and does nothing if the profile exists. `conan profile show` prints the profile in use.

## Add libraries to a project

If the project uses another package manager and the user has not asked for Conan, ask the user before switching.

If the project already has a `conanfile.py` or `conanfile.txt`, add the requirement to it, and install with the profiles and arguments that its CI or README use. Conan fails with `Ambiguous command` if a folder has both files. Otherwise, declare the dependencies in a `conanfile.txt` next to `CMakeLists.txt`:

```ini
[requires]
zlib/1.3.1

[generators]
CMakeDeps
CMakeToolchain

[layout]
cmake_layout
```

Install the dependencies, then configure and build with the presets that `conan install` generates:

```bash
conan install . --build=missing
cmake --preset conan-release
cmake --build --preset conan-release
```

- `--build=missing` builds from source the packages that have no prebuilt binary for the profile.
- `conan install` prints the `find_package()` calls and targets to use in `CMakeLists.txt`, after the line `CMakeDeps necessary find_package() and targets for your CMakeLists.txt`. Use those names, which often differ from the package name, as in `ZLIB::ZLIB` for `zlib`.
- If the build fails to link with `CMakeDeps`, replace it with `CMakeConfigDeps` (Conan 2.25 or later, in preview since 2.36). It creates real imported targets, which avoids some link errors with transitive shared libraries.
- For a Debug build, run `conan install . -s build_type=Debug --build=missing` and use `conan-debug` instead of `conan-release` in both CMake commands.
- With Visual Studio, Ninja Multi-Config and other multi-config generators, always configure with `cmake --preset conan-default`, and build with `cmake --build --preset conan-release` or `cmake --build --preset conan-debug`.
- Presets need CMake 3.23 or newer. With an older CMake, pass the toolchain that `conan install` writes in the generators folder: `cmake -B build/Release -DCMAKE_TOOLCHAIN_FILE=build/Release/generators/conan_toolchain.cmake -DCMAKE_BUILD_TYPE=Release`.

Use a `conanfile.py` instead when the project needs logic, such as a requirement for one OS only:

```python
from conan import ConanFile
from conan.tools.cmake import cmake_layout


class AppRecipe(ConanFile):
    settings = "os", "compiler", "build_type", "arch"
    generators = "CMakeDeps", "CMakeToolchain"

    def requirements(self):
        self.requires("zlib/1.3.1")
        if self.settings.os == "Linux":
            self.requires("libalsa/1.2.13")

    def layout(self):
        cmake_layout(self)
```

For a project that does not use CMake, replace `CMakeDeps` and `CMakeToolchain` with the generators of its build system: `MesonToolchain` and `PkgConfigDeps` for Meson, `MSBuildDeps` and `MSBuildToolchain` for Visual Studio projects (`.vcxproj`), and `AutotoolsToolchain` and `AutotoolsDeps` for Autotools.

## Options

Set options such as `shared` in the `[options]` section of `conanfile.txt`, as in `zlib/*:shared=True`, with `default_options = {"zlib/*:shared": True}` in a `conanfile.py`, or on the command line, as in `conan install . -o "zlib/*:shared=True" --build=missing`. The pattern `*:shared=True` applies to every package.

- `conan graph info --requires=zlib/1.3.1 -r=conancenter --filter=options --filter=options_definitions` lists the options of a package with their default and possible values.
- ConanCenter may have no prebuilt binary for a value other than the default. Pass the same `-o` to the commands in "Check prebuilt binaries".
- Before running an executable linked to shared libraries, run the `conanrun` script that `conan install` writes in the generators folder: `conanrun.sh` with `source`, `conanrun.bat`, or `conanrun.ps1` (Conan 2.34 or later). You can also add `--deployer=runtime_deploy --deployer-folder=build/Release` to `conan install`, which copies the libraries next to the executable.

## Find packages and versions

- `conan search zlib` lists the versions of a package in the configured remotes. It matches the whole name, and it accepts patterns, as in `conan search "*json*"`.
- Pick a version from those lists instead of one you remember. Write ConanCenter references as `name/version`, without `@user/channel`.
- A version range, as in `zlib/[>=1.3 <2]`, takes the newest matching version in the Conan cache, and looks in the remotes only when nothing in the cache matches. Add `--update` to `conan install` to get the newest matching version in the remotes.

## Lockfiles

Use a lockfile when the project has a `conan.lock` or needs the same dependency versions on every machine. `conan lock create .` writes `conan.lock` next to the conanfile, and `conan install` uses it when it finds it there. Commit it.

- After adding a requirement, run `conan lock create .` again. It keeps the locked versions and adds the new ones.
- To move to newer versions, delete `conan.lock` and create it again.

## Check prebuilt binaries

ConanCenter has binaries for common configurations. For the rest, `--build=missing` compiles from source, which can take a long time for big libraries. To check before installing:

- `conan graph info --requires=zlib/1.3.1 -r=conancenter --filter=binary` shows `binary: Download` if the remote has a binary for the profile, `binary: Cache` if it is already in the Conan cache, and `binary: Missing` if it has to be built.
- `conan graph explain --requires=zlib/1.3.1 -r=conancenter` shows the closest binary and the settings that differ.

## Fix common errors

| Error | Fix |
|---|---|
| `The default host profile '...' doesn't exist` | Run `conan profile detect --exist-ok` |
| `Missing prebuilt package for '...'` | Add `--build=missing`. To see why there is no binary, run the failing command with `conan graph explain` instead of `conan install`, with the same profiles, settings and options and without `--build=missing` |
| `Unable to find '...' in remotes` | Check the name and version with `conan search "*<name>*"`, and remove any `@user/channel`. If it finds nothing, package the library with a recipe, as in `references/recipes.md` |
| `Version conflict: Conflict between ... and ... in the graph` | Pick one version and force it from a `conanfile.py`, as in `self.requires("zlib/1.3.1", force=True)`. A `conanfile.txt` cannot force a version. If the project requires one of the two versions, force that one. Lowering the project's requirement to match the dependency downgrades the library without the user asking for it |
| `Package '...' not resolved` with `Max retries exceeded` or `ProxyError` | Conan cannot reach the remote. In a sandbox with a network allowlist, ask the user to allow `center2.conan.io`. Building from source also needs the download sites of the libraries |
| `Current cppstd (14) is lower than the required C++ standard (17)`, or another message asking for a newer C++ standard | Add `-s compiler.cppstd=17` to the command, or set `compiler.cppstd=17` in the profile |
| `Invalid setting '...' is not a valid 'settings.compiler.version' value` | The compiler is newer than the installed Conan. Add its version to `settings_user.yml` in the folder that `conan config home` prints, as in `compiler: {gcc: {version: ["15"]}}` |
| `Requirement '...' not in lockfile` | Run `conan lock create .` |
| `ImportError: cannot import name 'ConanFile' from 'conans'` or `Invalid generator 'cmake'` | Conan 1 syntax. Translate it with `references/conan1-migration.md` |
| CMake: `Could not find a package configuration file provided by "X"` | CMake ran without the Conan toolchain. Configure with the preset, and use the `find_package()` name that `conan install` printed |

## Report bugs

If Conan prints a Python traceback from its own code instead of an `ERROR:` message, it is probably a Conan bug. Search the existing issues first, and if one matches, give the user its link. Otherwise, write the whole report for the user, ready to paste: a title, what happened and what was expected, the output of `conan --version`, the profile, the command, the full error and a minimal conanfile that reproduces it. Conan bugs go to https://github.com/conan-io/conan/issues, and bugs in a ConanCenter recipe go to https://github.com/conan-io/conan-center-index/issues. Let the user open the issue.
