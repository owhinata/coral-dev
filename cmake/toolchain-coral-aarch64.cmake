# toolchain-coral-aarch64.cmake
# Coral Dev Board (Debian 13 arm64) 向けクロスコンパイル設定
#
# コンパイラは edgetpu/docker のイメージ（Debian 13、GCC 14、ボードと同じ glibc / libstdc++）
# の中で動かす（cmake/docker/docker-cc）。イメージがない、または Dockerfile が変わった場合は、
# 設定時にイメージを作る。ソースとビルドディレクトリはリポジトリの中に置くこと。

set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)

get_filename_component(CORAL_REPO_DIR "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
set(CORAL_BUILDER_IMAGE coral-edgetpu-builder)

# The compiler sees only the repository (mounted at the same path).
foreach(_dir "${CMAKE_SOURCE_DIR}" "${CMAKE_BINARY_DIR}")
    file(RELATIVE_PATH _rel "${CORAL_REPO_DIR}" "${_dir}")
    if(_rel MATCHES "^\\.\\./")
        message(FATAL_ERROR "${_dir} is outside ${CORAL_REPO_DIR}: the cross compiler runs in "
                            "Docker and sees only the repository.")
    endif()
endforeach()

# Build the image if it is missing or older than the Dockerfile. Skipped inside try_compile,
# which reads this file again.
if(NOT CMAKE_IN_TRY_COMPILE)
    set(_docker_dir "${CORAL_REPO_DIR}/edgetpu/docker")
    file(SHA256 "${_docker_dir}/Dockerfile" _hash)
    execute_process(
        COMMAND docker image inspect -f "{{index .Config.Labels \"coral.dockerfile\"}}" ${CORAL_BUILDER_IMAGE}
        OUTPUT_VARIABLE _label OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
    if(NOT _label STREQUAL _hash)
        message(STATUS "Building the Docker image ${CORAL_BUILDER_IMAGE} (first time: a few minutes)")
        execute_process(
            COMMAND docker build --label coral.dockerfile=${_hash} -t ${CORAL_BUILDER_IMAGE} ${_docker_dir}
            RESULT_VARIABLE _rc)
        if(_rc)
            message(FATAL_ERROR "docker build failed")
        endif()
    endif()

    # The compiler runs in a long-lived container (cmake/docker/docker-cc). Replace it if it
    # was started from another image, so a rebuilt image takes effect at once.
    execute_process(COMMAND id -u OUTPUT_VARIABLE _uid OUTPUT_STRIP_TRAILING_WHITESPACE)
    execute_process(COMMAND sh -c "printf %s '${CORAL_REPO_DIR}' | cksum | cut -d' ' -f1"
                    OUTPUT_VARIABLE _cksum OUTPUT_STRIP_TRAILING_WHITESPACE)
    set(_container "coral-builder-${_uid}-${_cksum}")
    execute_process(COMMAND docker container inspect -f "{{.Image}}" ${_container}
                    OUTPUT_VARIABLE _running_image OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
    execute_process(COMMAND docker image inspect -f "{{.Id}}" ${CORAL_BUILDER_IMAGE}
                    OUTPUT_VARIABLE _image OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
    if(_running_image AND NOT _running_image STREQUAL _image)
        message(STATUS "Replacing the build container ${_container} (image changed)")
        execute_process(COMMAND docker rm -f ${_container} OUTPUT_QUIET ERROR_QUIET)
    endif()
endif()

set(CMAKE_C_COMPILER   "${CMAKE_CURRENT_LIST_DIR}/docker/aarch64-linux-gnu-gcc")
set(CMAKE_CXX_COMPILER "${CMAKE_CURRENT_LIST_DIR}/docker/aarch64-linux-gnu-g++")

# Dependency files without the image's system headers (see the file)
set(CMAKE_USER_MAKE_RULES_OVERRIDE "${CMAKE_CURRENT_LIST_DIR}/docker/rules-override.cmake")

# Compile flags
set(CMAKE_C_FLAGS_INIT   "-Wall -O2 -g")
set(CMAKE_CXX_FLAGS_INIT "-Wall -O2 -g")

# Host programs only; the target headers and libraries are those of the image.
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
