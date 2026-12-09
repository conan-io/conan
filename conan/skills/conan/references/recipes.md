# Creating Conan packages

Start from a template instead of writing a recipe from memory:

```bash
conan new cmake_lib -d name=hello -d version=1.0
conan create . --build=missing
```

`conan new` writes a `conanfile.py`, the library sources and a `test_package/` folder. Add `-d requires=zlib/1.3.1` to declare a dependency. There are templates for other build systems, such as `cmake_exe`, `header_lib`, `meson_lib`, `autotools_lib`, `msbuild_lib` and `bazel_lib`.

`conan create` exports the recipe, builds the package for the current profile, and then builds and runs `test_package/`, a small project that consumes the package to check that it works.

## Recipe structure

This is the recipe that `conan new cmake_lib` writes, without the optional metadata:

```python
from conan import ConanFile
from conan.tools.cmake import CMakeToolchain, CMake, cmake_layout, CMakeDeps


class helloRecipe(ConanFile):
    name = "hello"
    version = "1.0"
    package_type = "library"

    settings = "os", "compiler", "build_type", "arch"
    options = {"shared": [True, False], "fPIC": [True, False]}
    default_options = {"shared": False, "fPIC": True}

    # Sources are located in the same place as this recipe, copy them to the recipe
    exports_sources = "CMakeLists.txt", "src/*", "include/*"

    def config_options(self):
        if self.settings.os == "Windows":
            self.options.rm_safe("fPIC")

    def configure(self):
        if self.options.shared:
            self.options.rm_safe("fPIC")

    def layout(self):
        cmake_layout(self)

    def generate(self):
        deps = CMakeDeps(self)
        deps.generate()
        tc = CMakeToolchain(self)
        tc.generate()

    def build(self):
        cmake = CMake(self)
        cmake.configure()
        cmake.build()

    def package(self):
        cmake = CMake(self)
        cmake.install()

    def package_info(self):
        self.cpp_info.libs = ["hello"]
```

- To build sources downloaded from a URL, remove `exports_sources` and add a `source()` method that calls `get(self, url, sha256=..., strip_root=True)` from `conan.tools.files`.
- `package_info()` tells consumers what to link. If CMake consumers expect a specific name, set it with `self.cpp_info.set_property("cmake_file_name", "Hello")` and `self.cpp_info.set_property("cmake_target_name", "Hello::Hello")`.
- For a header-only library, start from `conan new header_lib -d name=hello -d version=1.0`.

## Conan 1 habits to replace in recipes

| Conan 1 | Conan 2 |
|---|---|
| `self.copy("*.h", dst="include")` | `copy(self, "*.h", self.source_folder, os.path.join(self.package_folder, "include"))` from `conan.tools.files` |
| `tools.get(...)` and `tools.patch(...)` | `get(self, ...)`, `patch(self, ...)` or `apply_conandata_patches(self)` from `conan.tools.files` |
| `del self.settings.compiler.libcxx` in a C library | `self.settings.rm_safe("compiler.libcxx")` and `self.settings.rm_safe("compiler.cppstd")` in `configure()` |
| `self.build_requires("cmake/...")` | `self.tool_requires("cmake/...")` in `build_requirements()` |

## Test the package

`test_package/conanfile.py` requires the package being created with `self.requires(self.tested_reference_str)`, builds a small example and runs it in `test()`. Guard the run with `can_run(self)` from `conan.tools.build`, because a cross-built example cannot run on the build machine.

`conan create` runs the test after building. To run it again without rebuilding the package, use `conan test test_package hello/1.0`.

## Upload

```bash
conan remote add myremote <url>
conan remote login myremote <user> -p <password>
conan upload "hello/*" -r=myremote -c
```

`-c` skips the confirmation. In CI, set the credentials with the `CONAN_LOGIN_USERNAME` and `CONAN_PASSWORD` environment variables instead of the login command.

## Recipes for ConanCenter

Recipes for ConanCenter go to the `conan-io/conan-center-index` repository on GitHub, which has its own rules, linters and recipe templates in its `docs/` folder. Read them before writing a recipe for that repository.
