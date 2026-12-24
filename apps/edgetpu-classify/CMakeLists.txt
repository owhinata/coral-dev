cmake_minimum_required(VERSION 3.16)
project(edgetpu-classify CXX)

# Image classification on the Edge TPU in C++: LiteRT's C API + libedgetpu,
# both linked as the shared libraries the board has installed
# (edgetpu/install-board.sh). See cmake/coral-edgetpu.cmake.

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-edgetpu.cmake)

add_executable(edgetpu_classify src/main.cc src/image.cc)
target_link_libraries(edgetpu_classify PRIVATE coral::edgetpu)

# --- Models and test data from google-coral/test_data ---
set(DATA_DIR "${CMAKE_CURRENT_BINARY_DIR}/data")
set(DATA_BASE_URL "https://github.com/google-coral/test_data/raw/master")
set(DATA_FILES
    mobilenet_v2_1.0_224_quant_edgetpu.tflite
    mobilenet_v2_1.0_224_quant.tflite
    imagenet_labels.txt
    grace_hopper.bmp
)
foreach(file ${DATA_FILES})
    if(NOT EXISTS "${DATA_DIR}/${file}")
        message(STATUS "Downloading ${file} ...")
        file(DOWNLOAD "${DATA_BASE_URL}/${file}" "${DATA_DIR}/${file}" STATUS status)
        list(GET status 0 code)
        if(code)
            file(REMOVE "${DATA_DIR}/${file}")
            message(FATAL_ERROR "Downloading ${file} failed: ${status}")
        endif()
    endif()
endforeach()

# What the target deploy copies to the board
install(TARGETS edgetpu_classify DESTINATION .)
foreach(file ${DATA_FILES})
    install(FILES "${DATA_DIR}/${file}" DESTINATION .)
endforeach()

# --- Deploy / Run ---
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)

set(CLASSIFY "./edgetpu_classify --labels imagenet_labels.txt --input grace_hopper.bmp")
coral_add_board_targets(
    RUN "${CLASSIFY} --model mobilenet_v2_1.0_224_quant_edgetpu.tflite"
    DEPENDS edgetpu_classify)

# --- Tests (ctest, on the board) ---
coral_add_board_test(classify-edgetpu
    "${CLASSIFY} --model mobilenet_v2_1.0_224_quant_edgetpu.tflite" "military uniform"
    LABELS edgetpu)
coral_add_board_test(classify-cpu
    "${CLASSIFY} --model mobilenet_v2_1.0_224_quant.tflite --cpu" "military uniform"
    LABELS cpu)
