import platform
import textwrap
import pytest

from conan.test.assets.sources import gen_function_c, gen_function_h, gen_function_cpp
from conan.test.utils.tools import TestClient


@pytest.mark.tool("cmake")
def test_cxx_only_project_links_c_library():
    """
    When the consumer enables only CXX (project(myapp CXX)), the generated CMake config
    must not SEND_ERROR for a dependency with C linkage. CXX implies C linkage support,
    so the template adds "C" to the enabled languages check when "CXX" is present.
    """
    c = TestClient()
    # C library package: builds a static C lib, declares languages = "C" so link_languages = ["C"]
    hello_c = gen_function_c(name="hello")
    hello_h = gen_function_h(name="hello")
    hello_cmake = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(hello C)
        add_library(hello STATIC src/hello.c)
        target_include_directories(hello PUBLIC
          $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
          $<INSTALL_INTERFACE:include>)
        install(TARGETS hello
          ARCHIVE DESTINATION lib
          INCLUDES DESTINATION include)
        install(FILES include/hello.h DESTINATION include)
        """)
    hello_conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout

        class Clib(ConanFile):
            name = "hello"
            version = "0.1"
            settings = "os", "compiler", "build_type", "arch"
            package_type = "static-library"
            generators = "CMakeToolchain"
            exports_sources = "CMakeLists.txt", "src/*", "include/*"
            languages = "C"

            def layout(self):
                cmake_layout(self)

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()

            def package(self):
                cmake = CMake(self)
                cmake.install()

            def package_info(self):
                self.cpp_info.libs = ["hello"]
        """)
    c.save({
        "hello/conanfile.py": hello_conanfile,
        "hello/CMakeLists.txt": hello_cmake,
        "hello/src/hello.c": hello_c,
        "hello/include/hello.h": hello_h,
    })
    c.run("create hello")

    # Consumer: project(CXX) only - no C in project(). Links to C library.
    consumer_cmake = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(myapp CXX)

        find_package(hello CONFIG REQUIRED)

        add_executable(app main.cpp)
        target_link_libraries(app PRIVATE hello::hello)
        """)
    main_cpp = textwrap.dedent("""
        extern "C" {
            #include "hello.h"
        }
        int main() {
            hello();
        }
        """)
    consumer_conanfile = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout

        class Recipe(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            package_type = "application"
            generators = "CMakeToolchain", "CMakeConfigDeps"
            requires = "hello/0.1"

            def layout(self):
                cmake_layout(self)

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
                self.run(os.path.join(self.cpp.build.bindir, "app"), env="conanrun")
        """)
    c.save({
        "consumer/conanfile.py": consumer_conanfile,
        "consumer/CMakeLists.txt": consumer_cmake,
        "consumer/main.cpp": main_cpp,
    })
    c.run("build consumer")

    # If the fix were missing, CMake configure would SEND_ERROR: "Target hello::hello has C
    # linkage but C not enabled in project()". So reaching here and running the app proves the fix.
    assert "hello: Release!" in c.out



@pytest.mark.tool("cmake")
def test_c_only_project_links_shared_cxx_library():
    c = TestClient()
    cpplib_h = textwrap.dedent("""
        #pragma once
        #ifdef _WIN32
          #define CPPLIB_EXPORT __declspec(dllexport)
        #else
          #define CPPLIB_EXPORT
        #endif
        #ifdef __cplusplus
        extern "C" {
        #endif
        CPPLIB_EXPORT int cpplib(void);
        #ifdef __cplusplus
        }
        #endif
        """)
    cpplib_cpp = textwrap.dedent("""
        #include "cpplib.h"
        #include <string>
        int cpplib(void) { return (int)std::string("hello").size(); }
        """)
    cpplib_cmake = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(cpplib CXX)
        add_library(cpplib SHARED src/cpplib.cpp)
        set_target_properties(cpplib PROPERTIES PUBLIC_HEADER src/cpplib.h)
        install(TARGETS cpplib)
        """)
    cpplib_conanfile = textwrap.dedent("""
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout

        class CppLib(ConanFile):
            name = "cpplib"
            version = "0.1"
            settings = "os", "compiler", "build_type", "arch"
            package_type = "shared-library"
            generators = "CMakeToolchain"
            exports_sources = "CMakeLists.txt", "src/*"
            languages = "C++"

            def layout(self):
                cmake_layout(self)

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()

            def package(self):
                cmake = CMake(self)
                cmake.install()

            def package_info(self):
                self.cpp_info.libs = ["cpplib"]
        """)
    consumer_cmake = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(myapp C)
        find_package(cpplib CONFIG REQUIRED)
        add_executable(app main.c)
        target_link_libraries(app PRIVATE cpplib::cpplib)
        """)
    main_c = textwrap.dedent("""
        #include <stdio.h>
        #include "cpplib.h"
        int main(void) {
            printf("cpplib result: %d\\n", cpplib());
            return 0;
        }
        """)
    consumer_conanfile = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout

        class Recipe(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            package_type = "application"
            generators = "CMakeToolchain", "CMakeConfigDeps"
            requires = "cpplib/0.1"

            def layout(self):
                cmake_layout(self)

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
                self.run(os.path.join(self.cpp.build.bindir, "app"), env="conanrun")
        """)
    c.save({"cpplib/conanfile.py": cpplib_conanfile,
            "cpplib/CMakeLists.txt": cpplib_cmake,
            "cpplib/src/cpplib.h": cpplib_h,
            "cpplib/src/cpplib.cpp": cpplib_cpp,
            "consumer/conanfile.py": consumer_conanfile,
            "consumer/CMakeLists.txt": consumer_cmake,
            "consumer/main.c": main_c})
    c.run("create cpplib")
    c.run("build consumer")
    assert "has CXX linkage" not in c.out
    assert "cpplib result: 5" in c.out


@pytest.mark.skipif(platform.system() == "Windows", reason="Windows doesn't fail to link")
def test_auto_cppstd(matrix_c_interface_client):
    c = matrix_c_interface_client
    # IMPORTANT: This must be a C and CXX CMake project!!
    consumer = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(myapp C CXX)

        find_package(matrix REQUIRED)

        add_executable(app app.c)
        target_link_libraries(app PRIVATE matrix::matrix)
        """)

    conanfile = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout

        class Recipe(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            package_type = "application"
            generators = "CMakeToolchain", "CMakeConfigDeps"
            requires = "matrix/0.1"

            def layout(self):
                cmake_layout(self)

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
                self.run(os.path.join(self.cpp.build.bindir, "app"), env="conanrun")
        """)
    app = textwrap.dedent("""
        #include "matrix.h"
        int main(){
            matrix();
            return 0;
        }
        """)
    c.save({"conanfile.py": conanfile,
            "CMakeLists.txt": consumer,
            "app.c": app}, clean_first=True)
    c.run(f"build .")
    assert "Hello Matrix!" in c.out


@pytest.mark.tool("cmake", "3.27")
def test_inter_component_vis():
    tc = TestClient()
    matrix_cpp = gen_function_cpp(name="matrix")
    matrix_h = gen_function_h(name="matrix")

    engine_cpp = gen_function_cpp(name="engine", includes=["matrix"], calls=["matrix"])
    engine_h = gen_function_h(name="engine")

    cmakelists = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.27)
        project(mylib CXX)

        add_library(matrix src/matrix.cpp src/matrix.h)
        add_library(engine src/engine.cpp src/engine.h)

        set_target_properties(matrix PROPERTIES PUBLIC_HEADER src/matrix.h)
        set_target_properties(engine PROPERTIES PUBLIC_HEADER src/engine.h)

        target_link_libraries(engine PRIVATE matrix)

        include(GNUInstallDirs)
        install(TARGETS matrix engine
                EXPORT mylibTargets
                RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
                LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
                ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
                PUBLIC_HEADER DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
        """)

    conanfile = textwrap.dedent("""\
        from conan import ConanFile
        from conan.tools.cmake import CMake

        class HelloConan(ConanFile):
            name = 'mylib'
            version = '0.1'
            exports_sources = "CMakeLists.txt", "src/*"
            generators = "CMakeConfigDeps", "CMakeToolchain"
            settings = "os", "compiler", "arch", "build_type"
            options = {"shared": [True, False]}
            default_options = {"shared": True}

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()

            def package(self):
                cmake = CMake(self)
                cmake.install()

            def package_info(self):
                self.cpp_info.components["matrix"].libs = ['matrix']
                self.cpp_info.components["engine"].libs = ['engine']
                self.cpp_info.components["engine"].requires = ['matrix']
        """)

    test_package_cml = textwrap.dedent("""
        cmake_minimum_required(VERSION 3.15)
        project(test_package CXX)

        find_package(mylib CONFIG REQUIRED)
        add_executable(example src/main.cpp)

        # Uses matrix too, but only links to engine.
        # Note that old CMakeDeps used to transitively link matrix
        target_link_libraries(example PRIVATE mylib::engine)
        """)
    test_package_cpp = gen_function_cpp(name="main", includes=["engine", "matrix"],
                                        calls=["engine", "matrix"])
    test_conanfile = textwrap.dedent("""
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMake, cmake_layout

        class TestPkg(ConanFile):
            settings = "os", "compiler", "arch", "build_type"
            generators = "CMakeConfigDeps", "CMakeToolchain"

            def requirements(self):
                self.requires(self.tested_reference_str)

            def layout(self):
                cmake_layout(self)

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()

            def test(self):
                cmd = os.path.join(self.cpp.build.bindir, "example")
                self.run(cmd, env="conanrun")
        """)

    tc.save({"CMakeLists.txt": cmakelists,
             "src/matrix.cpp": matrix_cpp,
             "src/matrix.h": matrix_h,
             "src/engine.cpp": engine_cpp,
             "src/engine.h": engine_h,
             "conanfile.py": conanfile,
             "test_package/CMakeLists.txt": test_package_cml,
             "test_package/src/main.cpp": test_package_cpp,
             "test_package/conanfile.py": test_conanfile})

    tc.run("create")


@pytest.mark.tool("cmake", "3.27")
def test_compile_only_transitive_headers():
    """
    engine (SHARED) requires matrix with libs=False, headers=True, transitive_headers=True.
    engine's public header (engine.h) includes matrix.h, so consumers that include engine.h
    must have matrix's include directory on their compile path.
    The $<COMPILE_ONLY:matrix::matrix> in the generated cmake propagates that include directory
    for compilation without adding matrix to the link step.
    If those two lines are absent the consumer cannot find matrix.h and the build fails.
    """
    tc = TestClient()

    # matrix: installs only a header with an inline helper — nothing to link
    matrix_h = textwrap.dedent("""\
        #pragma once
        inline int matrix_value() { return 42; }
        """)
    matrix_conanfile = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.files import copy
        class Matrix(ConanFile):
            name = "matrix"
            version = "0.1"
            package_type = "header-library"
            exports_sources = "include/*"
            def package(self):
                copy(self, "*.h", src=self.source_folder, dst=self.package_folder)
        """)

    # engine: SHARED library whose public header exposes matrix.h
    engine_h = textwrap.dedent("""\
        #pragma once
        #include "matrix.h"
        #ifdef _WIN32
          #define ENGINE_EXPORT __declspec(dllexport)
        #else
          #define ENGINE_EXPORT
        #endif
        ENGINE_EXPORT int engine_get();
        """)
    engine_cpp = textwrap.dedent("""\
        #include "engine.h"
        int engine_get() { return matrix_value() + 1; }
        """)
    engine_cmake = textwrap.dedent("""\
        set(CMAKE_CXX_COMPILER_WORKS 1)
        set(CMAKE_CXX_ABI_COMPILED 1)
        cmake_minimum_required(VERSION 3.27)
        project(engine CXX)
        find_package(matrix REQUIRED CONFIG)
        add_library(engine SHARED src/engine.cpp)
        target_include_directories(engine PUBLIC
            $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
            $<INSTALL_INTERFACE:include>)
        target_link_libraries(engine PRIVATE matrix::matrix)
        install(TARGETS engine DESTINATION lib)
        install(FILES include/engine.h DESTINATION include)
        """)
    engine_conanfile = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMake
        class Engine(ConanFile):
            name = "engine"
            version = "0.1"
            package_type = "shared-library"
            settings = "os", "compiler", "build_type", "arch"
            exports_sources = "CMakeLists.txt", "src/*", "include/*"
            generators = "CMakeToolchain", "CMakeConfigDeps"
            def requirements(self):
                self.requires("matrix/0.1", transitive_headers=True)
            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
            def package(self):
                cmake = CMake(self)
                cmake.install()
            def package_info(self):
                self.cpp_info.libs = ["engine"]
        """)

    # consumer: exe that only links engine::engine but includes engine.h (which includes matrix.h)
    consumer_cmake = textwrap.dedent("""\
        set(CMAKE_CXX_COMPILER_WORKS 1)
        set(CMAKE_CXX_ABI_COMPILED 1)
        cmake_minimum_required(VERSION 3.27)
        project(consumer CXX)
        find_package(engine REQUIRED CONFIG)
        add_executable(app src/main.cpp)
        target_link_libraries(app PRIVATE engine::engine)
        """)
    consumer_cpp = textwrap.dedent("""\
        #include "engine.h"
        int main() {
            // matrix_value() is declared in matrix.h, included transitively via engine.h.
            // Without $<COMPILE_ONLY:matrix::matrix> in engine's cmake targets file the
            // compiler cannot find matrix.h and this line causes a build error.
            return engine_get() - matrix_value() - 1;
        }
        """)
    consumer_conanfile = textwrap.dedent("""\
        import os
        from conan import ConanFile
        from conan.tools.cmake import CMake
        class Consumer(ConanFile):
            settings = "os", "compiler", "build_type", "arch"
            generators = "CMakeToolchain", "CMakeConfigDeps"
            requires = "engine/0.1"

            def build(self):
                cmake = CMake(self)
                cmake.configure()
                cmake.build()
        """)

    tc.save({
        "matrix/include/matrix.h": matrix_h,
        "matrix/conanfile.py": matrix_conanfile,
        "engine/include/engine.h": engine_h,
        "engine/src/engine.cpp": engine_cpp,
        "engine/CMakeLists.txt": engine_cmake,
        "engine/conanfile.py": engine_conanfile,
        "consumer/src/main.cpp": consumer_cpp,
        "consumer/CMakeLists.txt": consumer_cmake,
        "consumer/conanfile.py": consumer_conanfile,
    })
    tc.run("create matrix")
    tc.run("create engine")
    tc.run("build consumer")
    # This fails to build if target_link_libraries({{lib}} INTERFACE $<COMPILE_ONLY is not there
