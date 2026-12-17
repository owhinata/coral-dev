# Edge TPU Compiler 16.0 (x86_64), the last version Google released.
#
# Google's Coral apt repository is gone. Ultralytics redistributes the unmodified files of the
# edgetpu-compiler 16.0 Debian package (Apache-2.0) and downloads them in its own Edge TPU export.
# The archive is fetched once into edgetpu/compiler/ (shared by all apps, not tracked; outside
# build/ so that cleaning a build does not drop it) and checked against its SHA-256. It runs
# without apt, sudo or system libraries (it carries its own loader and libc).
#
#   include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/edgetpu-compiler.cmake)
#   add_custom_command(... COMMAND ${EDGETPU_COMPILER} -s -o <dir> <model.tflite>
#                          DEPENDS ${EDGETPU_COMPILER} ...)
#
# Sets EDGETPU_COMPILER (the launcher script) and EDGETPU_COMPILER_VERSION.

set(EDGETPU_COMPILER_URL
    https://github.com/ultralytics/assets/releases/download/v0.0.0/edgetpu-compiler_16.0_amd64.tar.gz)
set(EDGETPU_COMPILER_SHA256 f9a97adbf2ff621d24a91721191264f2abc3c1db31e63d9a266d988f907269ce)
set(_edgetpu_compiler_dir ${CMAKE_CURRENT_LIST_DIR}/../edgetpu/compiler)
get_filename_component(_edgetpu_compiler_dir ${_edgetpu_compiler_dir} ABSOLUTE)
set(EDGETPU_COMPILER ${_edgetpu_compiler_dir}/usr/bin/edgetpu_compiler)
set(_stamp ${_edgetpu_compiler_dir}.stamp)

# Two apps may be configured at the same time
file(LOCK ${_edgetpu_compiler_dir}.lock GUARD FILE)
set(_have "")
if(EXISTS ${_stamp})
    file(READ ${_stamp} _have)
endif()
if(NOT EXISTS ${EDGETPU_COMPILER} OR NOT _have STREQUAL EDGETPU_COMPILER_SHA256)
    message(STATUS "Downloading Edge TPU Compiler 16.0")
    set(_archive ${_edgetpu_compiler_dir}.tar.gz)
    file(DOWNLOAD ${EDGETPU_COMPILER_URL} ${_archive}
        EXPECTED_HASH SHA256=${EDGETPU_COMPILER_SHA256} STATUS _status)
    list(GET _status 0 _code)
    if(NOT _code EQUAL 0)
        file(REMOVE ${_archive})
        message(FATAL_ERROR "Downloading the Edge TPU compiler failed: ${_status}")
    endif()
    file(REMOVE_RECURSE ${_edgetpu_compiler_dir})
    file(ARCHIVE_EXTRACT INPUT ${_archive} DESTINATION ${_edgetpu_compiler_dir})
    file(REMOVE ${_archive})
    # tar extraction through CMake does not keep the mode bits
    file(GLOB _bins ${_edgetpu_compiler_dir}/usr/bin/edgetpu_compiler_bin/*)
    file(CHMOD ${EDGETPU_COMPILER} ${_bins}
        PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ GROUP_EXECUTE WORLD_READ WORLD_EXECUTE)
    file(WRITE ${_stamp} ${EDGETPU_COMPILER_SHA256})
endif()
file(LOCK ${_edgetpu_compiler_dir}.lock RELEASE)

execute_process(COMMAND ${EDGETPU_COMPILER} --version
    OUTPUT_VARIABLE EDGETPU_COMPILER_VERSION OUTPUT_STRIP_TRAILING_WHITESPACE RESULT_VARIABLE _rc)
if(NOT _rc EQUAL 0)
    message(FATAL_ERROR "The Edge TPU compiler does not run: ${EDGETPU_COMPILER}")
endif()
message(STATUS "${EDGETPU_COMPILER_VERSION}")
