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
# into edgetpu/out/sysroot by edgetpu/build.sh. If that is missing or was built from other
# versions (edgetpu/versions.env), it is built here at configure time: ten minutes or more the
# first time. Needs cmake/toolchain-coral-aarch64.cmake.

if(TARGET coral::edgetpu)
    return()
endif()
if(NOT CMAKE_SYSTEM_PROCESSOR STREQUAL "aarch64")
    message(FATAL_ERROR "coral-edgetpu.cmake: configure with "
                        "-DCMAKE_TOOLCHAIN_FILE=<repo>/cmake/toolchain-coral-aarch64.cmake")
endif()

get_filename_component(_coral_edgetpu_dir "${CMAKE_CURRENT_LIST_DIR}/../edgetpu" ABSOLUTE)
set(CORAL_SYSROOT "${_coral_edgetpu_dir}/out/sysroot")
set(_coral_libdir "${CORAL_SYSROOT}/usr/lib/aarch64-linux-gnu")
set(_coral_stamp "${CORAL_SYSROOT}/.versions")
file(SHA256 "${_coral_edgetpu_dir}/versions.env" _coral_versions)
set(_coral_built "")
if(EXISTS "${_coral_stamp}")
    file(READ "${_coral_stamp}" _coral_built)
endif()

if(NOT _coral_built STREQUAL _coral_versions
   OR NOT EXISTS "${_coral_libdir}/libedgetpu.so.1"
   OR NOT EXISTS "${_coral_libdir}/libtensorflowlite_c.so.2")
    message(STATUS "Building libedgetpu and LiteRT into ${CORAL_SYSROOT} (first time: ten minutes or more)")
    foreach(_step fetch build litert package)
        message(STATUS "edgetpu/build.sh ${_step}")
        execute_process(COMMAND "${_coral_edgetpu_dir}/build.sh" ${_step} RESULT_VARIABLE _rc)
        if(_rc)
            message(FATAL_ERROR "edgetpu/build.sh ${_step} failed")
        endif()
    endforeach()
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
