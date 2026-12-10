---
name: conan
description: Conan 2, the C and C++ package manager. Use when a project has a conanfile.txt or conanfile.py, before running conan commands, and when adding C or C++ libraries to any C or C++ project, such as one built with CMake, Meson, MSBuild or Autotools, even if the user does not name a package manager, unless the project already uses another one. Covers conan install with CMakeDeps and CMakeToolchain, CMake presets, profiles, options such as shared libraries, lockfiles, finding versions and prebuilt binaries in ConanCenter, fixing errors such as a missing default profile or a missing prebuilt package, replacing Conan 1 syntax (from conans import, generators = cmake, conanbuildinfo.cmake), creating packages with conan create and test_package, and cross-building.
---

# Conan 2

Conan is the package manager for C and C++. This skill is for Conan 2. Many examples online use Conan 1 syntax, which fails in Conan 2, so translate them with the table at the end instead of copying them. Before using an argument that this skill does not show, check it with the `-h` option of its command instead of relying on memory.

Read a reference when the task needs it:

- [references/recipes.md](references/recipes.md): writing a `conanfile.py` that creates a package, `conan create`, `test_package` and uploading packages.
- [references/cross-building.md](references/cross-building.md): building for another OS or architecture, such as Android or Linux on ARM.

For anything this skill does not cover, read the documentation index at https://docs.conan.io/2/llms.txt, which links the Conan documentation pages in Markdown. It documents the latest Conan release, which can be newer than the installed one.

## Before the first command

1. Check the version with `conan --version`. This skill is written for Conan 2.5 or later, and it gives the version of the few features that need a newer one. If it is older than 2.5, ask the user before upgrading it. Projects written for Conan 1 do not work with Conan 2, so upgrading from 1.x also means migrating the project. If it is 2.5 or later, do not upgrade it.
2. If Conan is not installed, install it. When the project lists Conan in its Python requirements, install that version in the project's virtual environment. Otherwise use `pipx install conan` or `uv tool install conan`, which install Conan in an environment of its own.
3. Create the default profile with `conan profile detect --exist-ok`. It detects the compiler of the machine, and it does nothing if the profile already exists. `conan profile show` prints the profile in use.

## Add libraries to a project

If the project already declares its dependencies with another package manager and the user has not asked for Conan, ask the user whether to use Conan or keep that package manager.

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

- `--build=missing` builds from source the packages that have no prebuilt binary for the profile. Without it, the install fails with `Missing prebuilt package`.
- `conan install` prints the `find_package()` calls and targets to use in `CMakeLists.txt`, after the line `CMakeDeps necessary find_package() and targets for your CMakeLists.txt`. Use those names. They often differ from the package name, as in `find_package(ZLIB)` and `ZLIB::ZLIB` for `zlib`.
- `CMakeConfigDeps` (Conan 2.25 or later) is the newer replacement of `CMakeDeps`, in preview since Conan 2.36. It creates real imported targets, which avoids some link errors with transitive shared libraries. If the build fails to link with `CMakeDeps`, replace it with `CMakeConfigDeps` in the generators.
- With Visual Studio, Ninja Multi-Config and other multi-config generators, configure with `cmake --preset conan-default` and build with `cmake --build --preset conan-release`.
- For a Debug build, run `conan install . -s build_type=Debug --build=missing`, then `cmake --preset conan-debug` and `cmake --build --preset conan-debug`. With a multi-config generator, configure with `cmake --preset conan-default` and build with `cmake --build --preset conan-debug`.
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

For a project that does not use CMake, replace `CMakeDeps` and `CMakeToolchain` with the generators of its build system: `MesonToolchain` and `PkgConfigDeps` for Meson, `MSBuildDeps` and `MSBuildToolchain` for Visual Studio projects (`.vcxproj`), and `AutotoolsToolchain` and `AutotoolsDeps` for Autotools. Their pages in the documentation show how to pass the generated files to the build system.

## Options

Options select a variant of a package, such as `shared` for a shared library instead of a static one. Set them in the `[options]` section of `conanfile.txt`, as in `zlib/*:shared=True`, with `default_options = {"zlib/*:shared": True}` in a `conanfile.py`, or on the command line, as in `conan install . -o "zlib/*:shared=True" --build=missing`. The pattern `*:shared=True` applies to every package.

- `conan graph info --requires=zlib/1.3.1 -r=conancenter --filter=options --filter=options_definitions` lists the options of a package with their default and possible values.
- ConanCenter may have no prebuilt binary for a value other than the default. Pass the same `-o` to the commands in "Check prebuilt binaries" to find out.
- A shared library must be found at run time. Before running the executable, run the `conanrun` script that `conan install` writes in the generators folder: `conanrun.sh` with `source`, `conanrun.bat`, or `conanrun.ps1` (Conan 2.34 or later). You can also add `--deployer=runtime_deploy --deployer-folder=build/Release` to `conan install`, which copies them next to the executable.

## Find packages and versions

- `conan search zlib` lists the versions of a package in the configured remotes. It matches the whole name, and it accepts patterns, as in `conan search "*json*"`.
- Pick a version from those lists instead of one you remember. Write ConanCenter references as `name/version`, without `@user/channel`.
- A version range, as in `zlib/[>=1.3 <2]`, takes the newest matching version in the Conan cache, and looks in the remotes only when nothing in the cache matches. Add `--update` to `conan install` to get the newest matching version in the remotes.

## Lockfiles

When the project already has a `conan.lock`, or needs the same dependency versions on every machine, use a lockfile. `conan lock create .` writes `conan.lock` next to the conanfile, with the exact version and revision of every dependency, including the transitive ones. `conan install` uses it whenever it finds it there. Keep it in version control, so that other machines and CI get the same versions.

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
| `Unable to find '...' in remotes` | Check the name and version with `conan search "*<name>*"`, and remove any `@user/channel`. If it finds nothing, the remotes do not have the library. Package it with a recipe, as in `references/recipes.md` |
| `Version conflict: Conflict between ... and ... in the graph` | Two packages require different versions of the same dependency. Pick one and force it from a `conanfile.py`, as in `self.requires("zlib/1.3.1", force=True)`. A `conanfile.txt` cannot force a version |
| `Package '...' not resolved` with `Max retries exceeded` or `ProxyError` | Conan cannot reach the remote. In a sandbox with a network allowlist, ask the user to allow `center2.conan.io`. Building from source also needs the download sites of the libraries |
| `Current cppstd (14) is lower than the required C++ standard (17)`, or another message asking for a newer C++ standard | Add `-s compiler.cppstd=17` to the command, or set `compiler.cppstd=17` in the profile |
| `Invalid setting '...' is not a valid 'settings.compiler.version' value` | The compiler is newer than the installed Conan. Add its version to `settings_user.yml` in the folder that `conan config home` prints, as in `compiler: {gcc: {version: ["15"]}}` |
| `Requirement '...' not in lockfile` | The conanfile has a requirement that `conan.lock` does not have. Run `conan lock create .` |
| `ImportError: cannot import name 'ConanFile' from 'conans'` or `Invalid generator 'cmake'` | Conan 1 syntax. Translate it with the table in "Conan 1 to Conan 2" |
| CMake: `Could not find a package configuration file provided by "X"` | CMake ran without the Conan toolchain. Configure with the preset, and use the `find_package()` name that `conan install` printed |

## Conan 1 to Conan 2

| Conan 1 | Conan 2 |
|---|---|
| `from conans import ConanFile, CMake, tools` | `from conan import ConanFile` and `from conan.tools.cmake import CMake` |
| `generators = "cmake"`, `cmake_find_package` or `cmake_paths` | `CMakeDeps` and `CMakeToolchain` |
| `include(${CMAKE_BINARY_DIR}/conanbuildinfo.cmake)` and `conan_basic_setup()` | `find_package()` and `target_link_libraries()` with the names that `conan install` prints |
| `CONAN_PKG::zlib` | The target that `conan install` prints, such as `ZLIB::ZLIB` |
| `conan install ..` from the build folder, or `--install-folder` | `conan install .` from the project folder, with `cmake_layout` |
| `conan profile new default --detect` | `conan profile detect --exist-ok` |
| `zlib/1.2.11@` or `zlib/1.2.11@conan/stable` | `zlib/1.2.11` |
| `conan create . user/channel` | `conan create .`, or `conan create . --user=user --channel=channel` to keep them |
| `conan user <user> -r <remote> -p <password>` | `conan remote login <remote> <user> -p <password>`, or the `CONAN_LOGIN_USERNAME` and `CONAN_PASSWORD` environment variables to keep the password out of the command |
| `conan upload <ref> --all -r <remote>` | `conan upload <ref> -r <remote>`. It uploads the binaries by default |
| `[imports]` in `conanfile.txt` or `imports()` in `conanfile.py` | Conan 2 does not run them, and gives no error. To copy the shared libraries of the dependencies, run `conan install . --deployer=runtime_deploy --deployer-folder=bin` |
| `self.deps_cpp_info["zlib"]` | `self.dependencies["zlib"].cpp_info` |
| `build_requires` or `[build_requires]` | `tool_requires` or `[tool_requires]` |
