# edgetpu-build.cmake — build the edgetpu project (edgetpu/CMakeLists.txt) from another project
#
#   include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/edgetpu-build.cmake)
#   edgetpu_build([TARGET <target>])   # default: the default targets (libraries, packages, sysroot)
#
# Runs at configure time: configures build/edgetpu the first time (with the Docker toolchain),
# then builds the target, which does nothing when it is up to date. The first build takes ten
# minutes or more. Sets EDGETPU_BUILD_DIR.

get_filename_component(_edgetpu_repo "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
set(EDGETPU_BUILD_DIR "${_edgetpu_repo}/build/edgetpu")

function(edgetpu_build)
    cmake_parse_arguments(arg "" "TARGET" "" ${ARGN})
    if(CMAKE_IN_TRY_COMPILE)
        return()
    endif()
    if(NOT EXISTS "${EDGETPU_BUILD_DIR}/CMakeCache.txt")
        message(STATUS "Configuring edgetpu in ${EDGETPU_BUILD_DIR}")
        execute_process(
            COMMAND "${CMAKE_COMMAND}" -G Ninja -S "${_edgetpu_repo}/edgetpu" -B "${EDGETPU_BUILD_DIR}"
                    "-DCMAKE_TOOLCHAIN_FILE=${_edgetpu_repo}/cmake/toolchain-coral-aarch64.cmake"
            RESULT_VARIABLE rc)
        if(rc)
            message(FATAL_ERROR "Configuring edgetpu failed")
        endif()
    endif()
    set(target_args)
    set(what "libedgetpu, LiteRT, sysroot")
    if(arg_TARGET)
        set(target_args --target "${arg_TARGET}")
        set(what "${arg_TARGET}")
    endif()
    message(STATUS "Building edgetpu (${what}) if out of date")
    execute_process(COMMAND "${CMAKE_COMMAND}" --build "${EDGETPU_BUILD_DIR}" ${target_args}
                    RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE out)
    if(rc)
        message(FATAL_ERROR "Building edgetpu failed:\n${out}")
    endif()
endfunction()
