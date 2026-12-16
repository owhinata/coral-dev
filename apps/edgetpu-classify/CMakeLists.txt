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

# --- Deploy / Run ---
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

set(DEPLOY_DIR /home/mendel/work/edgetpu-classify)
set(DEPLOY_FILES "$<TARGET_FILE:edgetpu_classify>:edgetpu_classify")
foreach(file ${DATA_FILES})
    list(APPEND DEPLOY_FILES "${DATA_DIR}/${file}:${file}")
endforeach()
coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    DEPENDS edgetpu_classify
    FILES ${DEPLOY_FILES}
)

set(CLASSIFY "${DEPLOY_DIR}/edgetpu_classify --labels ${DEPLOY_DIR}/imagenet_labels.txt --input ${DEPLOY_DIR}/grace_hopper.bmp")
coral_add_run_target(
    COMMAND "${CLASSIFY} --model ${DEPLOY_DIR}/mobilenet_v2_1.0_224_quant_edgetpu.tflite"
)

# --- Tests (ctest, on the board) ---
enable_testing()
add_test(NAME classify-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${CLASSIFY} --model ${DEPLOY_DIR}/mobilenet_v2_1.0_224_quant_edgetpu.tflite")
set_tests_properties(classify-edgetpu PROPERTIES LABELS "edgetpu"
    PASS_REGULAR_EXPRESSION "military uniform")
add_test(NAME classify-cpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${CLASSIFY} --model ${DEPLOY_DIR}/mobilenet_v2_1.0_224_quant.tflite --cpu")
set_tests_properties(classify-cpu PROPERTIES LABELS "cpu"
    PASS_REGULAR_EXPRESSION "military uniform")
