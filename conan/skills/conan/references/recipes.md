# Creating Conan packages

Start from a template instead of writing a recipe from memory:

```bash
conan new cmake_lib -d name=hello -d version=1.0
conan create . --build=missing
```

`conan new` writes a `conanfile.py`, the library sources and a `test_package/` folder. Add `-d requires=zlib/1.3.1` to declare a dependency. There are templates for other build systems, such as `cmake_exe`, `meson_lib`, `autotools_lib`, `msbuild_lib` and `bazel_lib`. For a header-only library, use `header_lib` (Conan 2.17 or later).

`conan create` exports the recipe, builds the package for the current profile, and then builds and runs `test_package/`, a small project that consumes the package to check that it works.

## Adapt the generated recipe

- To build sources downloaded from a URL, remove `exports_sources` and list the URL and the SHA-256 of the archive for each version in a `conandata.yml` next to the recipe. Compute the hash with `sha256sum`, or `shasum -a 256` on macOS:

  ```yaml
  sources:
    "1.0":
      url: "https://example.com/hello-1.0.tar.gz"
      sha256: "<sha256 of the archive>"
  ```

  Then add a `source()` method that calls `get(self, **self.conan_data["sources"][self.version], strip_root=True)` from `conan.tools.files`. The same recipe builds every version listed there.
- `package_info()` tells consumers what to link. If CMake consumers expect a specific name, set it with `self.cpp_info.set_property("cmake_file_name", "Hello")` and `self.cpp_info.set_property("cmake_target_name", "Hello::Hello")`.

## Conan 1 habits to replace in recipes

| Conan 1 | Conan 2 |
|---|---|
| `self.copy("*.h", dst="include")` | `copy(self, "*.h", self.source_folder, os.path.join(self.package_folder, "include"))` from `conan.tools.files` |
| `tools.get(...)` and `tools.patch(...)` | `get(self, ...)`, `patch(self, ...)` or `apply_conandata_patches(self)` from `conan.tools.files` |
| `del self.settings.compiler.libcxx` in a C library | `languages = "C"` in the recipe. It removes `compiler.libcxx` and `compiler.cppstd` |
| `self.build_requires("cmake/...")` | `self.tool_requires("cmake/...")` in `build_requirements()` |
| `self.cpp_info.names["cmake_find_package"]` | `self.cpp_info.set_property("cmake_file_name", ...)` and `"cmake_target_name"` |

## Test the package

`test_package/conanfile.py` requires the package being created with `self.requires(self.tested_reference_str)`, builds a small example and runs it in `test()`. Guard the run with `can_run(self)` from `conan.tools.build`, because a cross-built example cannot run on the build machine.

`conan create` runs the test after building. To run it again without rebuilding the package, use `conan test test_package hello/1.0`.

## Upload

Uploading publishes the package on a server for other people, so do it only when the user asks. It usually runs in CI. Do not write passwords in commands or files. Set the `CONAN_LOGIN_USERNAME` and `CONAN_PASSWORD` environment variables from the CI secrets, and Conan uses them when the server asks for credentials:

```bash
conan remote add myremote <url>
conan upload "hello/*" -r=myremote -c
```

`-c` skips the confirmation that Conan asks for a pattern with `*`.

## Recipes for ConanCenter

Recipes for ConanCenter go to the `conan-io/conan-center-index` repository on GitHub, which has its own rules, linters and recipe templates in its `docs/` folder. Read them before writing a recipe for that repository.
