# edgetpu-build.cmake — build the edgetpu project (edgetpu/CMakeLists.txt) from another project
#
#   include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/edgetpu-build.cmake)
#   edgetpu_configure()                 # configure build/edgetpu if it is not yet
#   edgetpu_build([TARGET <target>])    # configure, then build now (default: libraries, packages,
#                                       # sysroot); does nothing when it is up to date
#   edgetpu_add_build_target(<name> TARGET <target> [ALL])
#                                       # a target of this project that builds <target> of
#                                       # build/edgetpu at build time
#
# For projects that are configured with the command coral (apps/coral.sh): build/edgetpu is
# configured and built in the same container. Its first build takes ten minutes or more. Sets
# EDGETPU_BUILD_DIR.

get_filename_component(_edgetpu_repo "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
set(EDGETPU_BUILD_DIR "${_edgetpu_repo}/build/edgetpu")

function(edgetpu_configure)
    if(CMAKE_IN_TRY_COMPILE)
        return()
    endif()
    if(NOT EXISTS "${EDGETPU_BUILD_DIR}/CMakeCache.txt")
        message(STATUS "Configuring edgetpu in ${EDGETPU_BUILD_DIR}")
        execute_process(
            COMMAND "${CMAKE_COMMAND}" -G Ninja -S "${_edgetpu_repo}/edgetpu" -B "${EDGETPU_BUILD_DIR}"
                    "-DCMAKE_TOOLCHAIN_FILE=${_edgetpu_repo}/cmake/aarch64-toolchain.cmake"
            RESULT_VARIABLE rc)
        if(rc)
            message(FATAL_ERROR "Configuring edgetpu failed")
        endif()
    endif()
endfunction()

function(edgetpu_build)
    cmake_parse_arguments(arg "" "TARGET" "" ${ARGN})
    if(CMAKE_IN_TRY_COMPILE)
        return()
    endif()
    edgetpu_configure()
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

function(edgetpu_add_build_target name)
    cmake_parse_arguments(arg "ALL" "TARGET" "" ${ARGN})
    edgetpu_configure()
    set(all)
    if(arg_ALL)
        set(all ALL)
    endif()
    add_custom_target(${name} ${all}
        COMMAND "${CMAKE_COMMAND}" --build "${EDGETPU_BUILD_DIR}" --target "${arg_TARGET}"
        COMMENT "Building ${arg_TARGET} in ${EDGETPU_BUILD_DIR}"
        USES_TERMINAL VERBATIM)
endfunction()
