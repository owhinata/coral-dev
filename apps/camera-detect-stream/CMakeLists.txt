cmake_minimum_required(VERSION 3.16)
project(camera-detect-stream NONE)

# --- Download the model and labels from google-coral/test_data ---
set(DATA_DIR "${CMAKE_CURRENT_BINARY_DIR}/data")
set(DATA_BASE_URL "https://github.com/google-coral/test_data/raw/master")

file(MAKE_DIRECTORY ${DATA_DIR})

set(DATA_FILES
    ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite
    coco_labels.txt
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

set(DEPLOY_DIR /home/mendel/work/camera-detect-stream)
# PyCoral lives in the venv, not in the system python3.
set(BOARD_PYTHON /home/mendel/.venvs/litert/bin/python)

set(DEPLOY_FILES
    "${CMAKE_CURRENT_SOURCE_DIR}/src/camera_detect_stream.py:camera_detect_stream.py"
)
foreach(file ${DATA_FILES})
    list(APPEND DEPLOY_FILES "${DATA_DIR}/${file}:${file}")
endforeach()

coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    FILES ${DEPLOY_FILES}
)

# Serves http://<board>:8080/ until Ctrl-C.
coral_add_run_target(
    COMMAND "${BOARD_PYTHON} ${DEPLOY_DIR}/camera_detect_stream.py"
)

# --- Test (ctest): run for 10 s and check that frames were processed ---
enable_testing()

add_test(NAME camera-detect-stream
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "${BOARD_PYTHON} ${DEPLOY_DIR}/camera_detect_stream.py --duration 10"
)
set_tests_properties(camera-detect-stream PROPERTIES
    LABELS "edgetpu;camera"
    PASS_REGULAR_EXPRESSION "\"processed_fps\": [1-9]"
)
