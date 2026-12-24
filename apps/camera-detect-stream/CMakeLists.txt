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

# What the target deploy copies to the board
install(FILES src/camera_detect_stream.py DESTINATION .)
foreach(file ${DATA_FILES})
    install(FILES "${DATA_DIR}/${file}" DESTINATION .)
endforeach()

# --- Deploy / run ---
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)

# Serves http://<board>:8080/ until Ctrl-C.
coral_add_board_targets(RUN "${BOARD_PYTHON} camera_detect_stream.py")

# --- Test (ctest): run for 10 s and check that frames were processed ---
coral_add_board_test(camera-detect-stream
    "${BOARD_PYTHON} camera_detect_stream.py --duration 10" "\"processed_fps\": [1-9]"
    LABELS edgetpu camera)
