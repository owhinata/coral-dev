cmake_minimum_required(VERSION 3.16)
project(litert-benchmark NONE)

# LiteRT's benchmark_model, cross-built by the edgetpu project (target benchmark). The default
# target of this project builds it there (the first time takes ten minutes or more).
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/edgetpu-build.cmake)
edgetpu_add_build_target(benchmark_model ALL TARGET benchmark)
set(BENCHMARK_MODEL "${EDGETPU_BUILD_DIR}/tools/benchmark_model")

# --- Download test models from google-coral/test_data ---
set(MODEL_DIR "${CMAKE_CURRENT_BINARY_DIR}/models")
set(MODEL_BASE_URL "https://github.com/google-coral/test_data/raw/master")

set(MODELS
    inception_v1_224_quant
    inception_v4_299_quant
    mobilenet_v1_1.0_224_quant
    mobilenet_v2_1.0_224_quant
    ssd_mobilenet_v1_coco_quant_postprocess
    ssd_mobilenet_v2_face_quant_postprocess
)

file(MAKE_DIRECTORY ${MODEL_DIR})

set(MODEL_FILES)
foreach(model ${MODELS})
    list(APPEND MODEL_FILES "${model}.tflite" "${model}_edgetpu.tflite")
endforeach()
foreach(file ${MODEL_FILES})
    if(NOT EXISTS "${MODEL_DIR}/${file}")
        message(STATUS "Downloading ${file} ...")
        file(DOWNLOAD "${MODEL_BASE_URL}/${file}" "${MODEL_DIR}/${file}" SHOW_PROGRESS)
    endif()
endforeach()

# --- Deploy ---
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

set(DEPLOY_DIR /home/mendel/work/litert-benchmark)

set(DEPLOY_FILES
    "${BENCHMARK_MODEL}:benchmark_model"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/litert-benchmark.sh:litert-benchmark.sh"
)
foreach(file ${MODEL_FILES})
    list(APPEND DEPLOY_FILES "${MODEL_DIR}/${file}:${file}")
endforeach()

coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    FILES ${DEPLOY_FILES}
)
add_dependencies(deploy benchmark_model)

coral_add_run_target(
    COMMAND "bash ${DEPLOY_DIR}/litert-benchmark.sh --device edgetpu"
)

# --- Tests (ctest) ---
enable_testing()

add_test(NAME benchmark-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "bash ${DEPLOY_DIR}/litert-benchmark.sh --device edgetpu"
)
set_tests_properties(benchmark-edgetpu PROPERTIES LABELS "edgetpu")

add_test(NAME benchmark-cpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "bash ${DEPLOY_DIR}/litert-benchmark.sh --device cpu"
)
set_tests_properties(benchmark-cpu PROPERTIES LABELS "cpu" TIMEOUT 600)
