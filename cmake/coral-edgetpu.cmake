# coral-edgetpu.cmake — libedgetpu and LiteRT for C/C++ apps on the Coral Dev Board
#
#   include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-edgetpu.cmake)
#   target_link_libraries(<app> PRIVATE coral::edgetpu)
#
# coral::edgetpu  libedgetpu.so.1 (edgetpu_c.h, edgetpu.h); brings coral::litert along
# coral::litert   LiteRT's C API, libtensorflowlite_c.so.2 (tflite/c/c_api.h)
#
# Both are shared libraries installed on the board by edgetpu/install-board.sh
# (libedgetpu1-std, libtensorflowlite-c2). The app links against the same packages, unpacked
# into build/edgetpu/sysroot by the edgetpu project (edgetpu/CMakeLists.txt). That project is
# configured and built here at configure time: the first time takes ten minutes or more, later
# it only checks that the sysroot is up to date. Needs cmake/toolchain-coral-aarch64.cmake.

if(TARGET coral::edgetpu)
    return()
endif()
if(NOT CMAKE_SYSTEM_PROCESSOR STREQUAL "aarch64")
    message(FATAL_ERROR "coral-edgetpu.cmake: configure with "
                        "-DCMAKE_TOOLCHAIN_FILE=<repo>/cmake/toolchain-coral-aarch64.cmake")
endif()

get_filename_component(_coral_repo "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
set(CORAL_EDGETPU_BUILD_DIR "${_coral_repo}/build/edgetpu")
set(CORAL_SYSROOT "${CORAL_EDGETPU_BUILD_DIR}/sysroot")
set(_coral_libdir "${CORAL_SYSROOT}/usr/lib/aarch64-linux-gnu")

if(NOT CMAKE_IN_TRY_COMPILE)
    if(NOT EXISTS "${CORAL_EDGETPU_BUILD_DIR}/CMakeCache.txt")
        message(STATUS "Configuring edgetpu in ${CORAL_EDGETPU_BUILD_DIR}")
        execute_process(
            COMMAND "${CMAKE_COMMAND}" -G Ninja -S "${_coral_repo}/edgetpu" -B "${CORAL_EDGETPU_BUILD_DIR}"
                    "-DCMAKE_TOOLCHAIN_FILE=${_coral_repo}/cmake/toolchain-coral-aarch64.cmake"
            RESULT_VARIABLE _rc)
        if(_rc)
            message(FATAL_ERROR "Configuring edgetpu failed")
        endif()
    endif()
    message(STATUS "Building edgetpu (libedgetpu, LiteRT, sysroot) if out of date")
    execute_process(COMMAND "${CMAKE_COMMAND}" --build "${CORAL_EDGETPU_BUILD_DIR}"
                    RESULT_VARIABLE _rc OUTPUT_VARIABLE _out ERROR_VARIABLE _out)
    if(_rc)
        message(FATAL_ERROR "Building edgetpu failed:\n${_out}")
    endif()
endif()

add_library(coral::litert SHARED IMPORTED)
set_target_properties(coral::litert PROPERTIES
    IMPORTED_LOCATION "${_coral_libdir}/libtensorflowlite_c.so.2"
    IMPORTED_SONAME libtensorflowlite_c.so.2
    INTERFACE_INCLUDE_DIRECTORIES "${CORAL_SYSROOT}/usr/include")

add_library(coral::edgetpu SHARED IMPORTED)
set_target_properties(coral::edgetpu PROPERTIES
    IMPORTED_LOCATION "${_coral_libdir}/libedgetpu.so.1"
    IMPORTED_SONAME libedgetpu.so.1
    INTERFACE_INCLUDE_DIRECTORIES "${CORAL_SYSROOT}/usr/include"
    INTERFACE_LINK_LIBRARIES coral::litert)
