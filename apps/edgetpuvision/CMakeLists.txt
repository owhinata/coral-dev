cmake_minimum_required(VERSION 3.16)
project(edgetpuvision NONE)

# Coral's edgetpuvision (camera -> Edge TPU -> display / browser), ported to
# this repository's board setup: Debian 13, GStreamer 1.26, Python 3.13,
# Mesa (etnaviv, GLES 2) and Weston. The upstream source is fetched at a pinned
# commit and patches/ is applied on top.

find_package(Git REQUIRED)

set(ETV_REPO "https://coral.googlesource.com/edgetpuvision")
set(ETV_COMMIT "d17d7fdfb92b6a0103f288522ad1b4d1fcca99c3")
set(ETV_SRC "${CMAKE_CURRENT_BINARY_DIR}/edgetpuvision-src")
set(ETV_TARBALL "${CMAKE_CURRENT_BINARY_DIR}/edgetpuvision.tar.gz")
file(GLOB ETV_PATCHES "${CMAKE_CURRENT_SOURCE_DIR}/patches/*.patch")
list(SORT ETV_PATCHES)

# --- Fetch upstream, apply the patches and pack what the board needs ---
# glsvgoverlaysink / glsvgoverlaysrc are left out: the port does not use them
# and they would only be loaded (and fail on GLES 2) by the plugin loader.
add_custom_command(
    OUTPUT ${ETV_TARBALL}
    COMMAND ${CMAKE_COMMAND} -E rm -rf ${ETV_SRC}
    COMMAND ${GIT_EXECUTABLE} clone --quiet ${ETV_REPO} ${ETV_SRC}
    COMMAND ${GIT_EXECUTABLE} -C ${ETV_SRC} checkout --quiet ${ETV_COMMIT}
    COMMAND ${GIT_EXECUTABLE} -C ${ETV_SRC} apply --whitespace=nowarn ${ETV_PATCHES}
    COMMAND ${CMAKE_COMMAND} -E chdir ${ETV_SRC}
            tar -czf ${ETV_TARBALL}
            --exclude=glsvgoverlaysink.py --exclude=glsvgoverlaysrc.py
            edgetpuvision plugins/python LICENSE
    DEPENDS ${ETV_PATCHES}
    COMMENT "Fetching edgetpuvision ${ETV_COMMIT} and applying patches"
    VERBATIM
)
add_custom_target(edgetpuvision ALL DEPENDS ${ETV_TARBALL})

# --- Download the models and labels from google-coral/test_data ---
set(DATA_DIR "${CMAKE_CURRENT_BINARY_DIR}/data")
set(DATA_BASE_URL "https://github.com/google-coral/test_data/raw/master")

file(MAKE_DIRECTORY ${DATA_DIR})

set(DATA_FILES
    ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite
    coco_labels.txt
    mobilenet_v2_1.0_224_quant_edgetpu.tflite
    imagenet_labels.txt
)

foreach(file ${DATA_FILES})
    if(NOT EXISTS "${DATA_DIR}/${file}")
        message(STATUS "Downloading ${file} ...")
        file(DOWNLOAD
            "${DATA_BASE_URL}/${file}"
            "${DATA_DIR}/${file}"
            SHOW_PROGRESS
        )
    endif()
endforeach()

# --- Deploy / run ---
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

set(DEPLOY_DIR /home/mendel/work/edgetpuvision)

set(DEPLOY_FILES
    "${ETV_TARBALL}:edgetpuvision.tar.gz"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/edgetpuvision.sh:edgetpuvision.sh"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/run_app.py:run_app.py"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/yolo26_detect.py:yolo26_detect.py"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/setup-board.sh:setup-board.sh"
)
foreach(file ${DATA_FILES})
    list(APPEND DEPLOY_FILES "${DATA_DIR}/${file}:${file}")
endforeach()

coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    DEPENDS edgetpuvision
    FILES ${DEPLOY_FILES}
)
# Unpack on the board, replacing the previous copy, when the tarball has changed. It stays
# there, so deploying again does not send it again.
foreach(target deploy deploy-force)
    add_custom_command(TARGET ${target} POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
                ${_CORAL_SCRIPTS_DIR}/run.sh
                "cd ${DEPLOY_DIR} && if ! sha256sum -c --status .edgetpuvision.sha256 2>/dev/null || [ ! -d edgetpuvision ]; then rm -rf edgetpuvision plugins && tar -xzf edgetpuvision.tar.gz && sha256sum edgetpuvision.tar.gz > .edgetpuvision.sha256; fi"
        VERBATIM
    )
endforeach()

# Object detection on the HDMI display (Weston) until Ctrl-C.
coral_add_run_target(
    COMMAND "bash ${DEPLOY_DIR}/edgetpuvision.sh detect"
)

# Object detection streamed to a browser: http://<board>:4664/ until Ctrl-C.
add_custom_target(run-server
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh
            "bash ${DEPLOY_DIR}/edgetpuvision.sh detect_server"
    USES_TERMINAL
    COMMENT "Running edgetpu_detect_server on Coral Dev Board"
)
add_dependencies(run-server deploy)

# YOLO26n on the HDMI display. The models and the runtime come from apps/yolo26
# (cmake --build build/yolo26 --target deploy) and are not deployed from here.
add_custom_target(run-yolo26
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh
            "bash ${DEPLOY_DIR}/edgetpuvision.sh yolo26"
    USES_TERMINAL
    COMMENT "Running YOLO26n in edgetpuvision on Coral Dev Board"
)
add_dependencies(run-yolo26 deploy)

# YOLO26n streamed to a browser: http://<board>:4664/ until Ctrl-C.
add_custom_target(run-yolo26-server
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh
            "bash ${DEPLOY_DIR}/edgetpuvision.sh yolo26_server"
    USES_TERMINAL
    COMMENT "Running YOLO26n in edgetpuvision's streaming server on Coral Dev Board"
)
add_dependencies(run-yolo26-server deploy)

# --- Test (ctest): run headless for 10 s and check that frames were inferred ---
enable_testing()

add_test(NAME edgetpuvision-detect
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "ETV_DURATION=10 bash ${DEPLOY_DIR}/edgetpuvision.sh detect --displaymode none --print"
)
set_tests_properties(edgetpuvision-detect PROPERTIES
    LABELS "edgetpu;camera;gpu"
    PASS_REGULAR_EXPRESSION "Inference \\(rate=[1-9]"
)

# Needs apps/yolo26 deployed.
add_test(NAME edgetpuvision-yolo26
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "ETV_DURATION=10 bash ${DEPLOY_DIR}/edgetpuvision.sh yolo26 --displaymode none --print"
)
set_tests_properties(edgetpuvision-yolo26 PROPERTIES
    LABELS "edgetpu;camera;gpu;yolo26"
    PASS_REGULAR_EXPRESSION "Inference \\(rate=[1-9]"
)
