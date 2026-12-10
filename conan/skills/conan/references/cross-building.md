# Cross-building with Conan 2

Conan uses two profiles. The host profile describes the machine where the binaries will run, and the build profile describes the machine that runs the build. Pass both:

```bash
conan install . -pr:h=profiles/android -pr:b=default --build=missing
```

Without `-pr:h`, Conan uses the default profile as host profile, and without `-pr:b`, as build profile. A profile can be a path, as above, or the name of a profile in the Conan home. `conan profile show -pr:h=profiles/android` prints the resolved profiles.

For a change that only needs other settings, such as building for Windows on ARM with MSVC from an x64 machine, override the host settings on the command line: `conan install . -s:h arch=armv8 --build=missing`.

## Host profiles

Set `compiler.version` to the version of the compiler that builds for the host, which is not always the one in the default profile.

Linux on ARM64 with a GCC cross compiler. Get its version with `aarch64-linux-gnu-gcc --version`:

```ini
[settings]
os=Linux
arch=armv8
compiler=gcc
compiler.version=12
compiler.libcxx=libstdc++11
compiler.cppstd=17
build_type=Release

[conf]
tools.build:compiler_executables={"c": "aarch64-linux-gnu-gcc", "cpp": "aarch64-linux-gnu-g++"}
```

Android with a local NDK. Get the clang version with `<ndk>/toolchains/llvm/prebuilt/<host>/bin/clang --version`:

```ini
[settings]
os=Android
os.api_level=24
arch=armv8
compiler=clang
compiler.version=18
compiler.libcxx=c++_shared
compiler.cppstd=17
build_type=Release

[conf]
tools.android:ndk_path=/path/to/android-ndk
```

Without a local NDK, replace the `[conf]` section with the NDK from ConanCenter. Find its versions with `conan search android-ndk`:

```ini
[tool_requires]
android-ndk/<version>
```

## Things to know

- Tools that run during the build, such as `cmake`, or `protobuf` for `protoc`, go in `tool_requires` or `build_requirements()`. Conan builds them for the build profile, so they run on the build machine. A package that the project also links, such as `protobuf`, goes in both `requires` and `tool_requires`. Write `self.tool_requires("protobuf/<host_version>")` in `build_requirements()`, which takes the version of the `protobuf` in `requires`, so that `protoc` matches the library.
- ConanCenter has few prebuilt binaries for less common targets, so `--build=missing` may build most dependencies from source.
- The CMake presets work the same as in a native build: `cmake --preset conan-release`.
- A cross-built executable cannot run on the build machine. In `test_package`, guard the run with `can_run(self)` from `conan.tools.build`. To check the result, run `file` on the executable or shared library, which prints its architecture, such as `ARM aarch64`.
