cmake_minimum_required(VERSION 3.16)
project(pycoral-benchmark NONE)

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

# Imprinting models (Edge TPU only)
set(IMPRINTING_MODELS
    mobilenet_v1_1.0_224_l2norm_quant
)

file(MAKE_DIRECTORY ${MODEL_DIR})

# Download imprinting models
foreach(model ${IMPRINTING_MODELS})
    if(NOT EXISTS "${MODEL_DIR}/${model}_edgetpu.tflite")
        message(STATUS "Downloading ${model}_edgetpu.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}_edgetpu.tflite"
            "${MODEL_DIR}/${model}_edgetpu.tflite"
            SHOW_PROGRESS
        )
    endif()
endforeach()

foreach(model ${MODELS})
    # CPU version
    if(NOT EXISTS "${MODEL_DIR}/${model}.tflite")
        message(STATUS "Downloading ${model}.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}.tflite"
            "${MODEL_DIR}/${model}.tflite"
            SHOW_PROGRESS
        )
    endif()

    # Edge TPU version
    if(NOT EXISTS "${MODEL_DIR}/${model}_edgetpu.tflite")
        message(STATUS "Downloading ${model}_edgetpu.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}_edgetpu.tflite"
            "${MODEL_DIR}/${model}_edgetpu.tflite"
            SHOW_PROGRESS
        )
    endif()
endforeach()

# What the target deploy copies to the board
install(FILES
    src/inference_benchmark.py
    src/softmax_regression_benchmark.py
    src/imprinting_benchmark.py
    src/online_imprinting_benchmark.py
    DESTINATION .)
foreach(model ${IMPRINTING_MODELS})
    install(FILES "${MODEL_DIR}/${model}_edgetpu.tflite" DESTINATION .)
endforeach()
foreach(model ${MODELS})
    install(FILES "${MODEL_DIR}/${model}.tflite" "${MODEL_DIR}/${model}_edgetpu.tflite"
            DESTINATION .)
endforeach()

# --- Deploy ---
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets()

# --- Tests (ctest) ---
coral_add_board_test(inference-edgetpu
    "${BOARD_PYTHON} inference_benchmark.py --device edgetpu" ""
    LABELS edgetpu inference)
coral_add_board_test(inference-cpu
    "${BOARD_PYTHON} inference_benchmark.py --device cpu" ""
    LABELS cpu inference)

# On the computer: the Python of the container (apps/coral.sh), or of the venv of the
# repository, with ai-edge-litert and numpy.
find_program(PYTHON3 python3
    HINTS /opt/litert/bin ${CMAKE_CURRENT_SOURCE_DIR}/../../.venv/bin NO_DEFAULT_PATH)
if(NOT PYTHON3)
    find_program(PYTHON3 python3)
endif()

add_test(NAME inference-cpu-local
    COMMAND ${PYTHON3} ${CMAKE_CURRENT_SOURCE_DIR}/src/inference_benchmark.py
            --device cpu --model-dir ${MODEL_DIR}
)
set_tests_properties(inference-cpu-local PROPERTIES LABELS "cpu;inference;local")

coral_add_board_test(softmax-regression
    "${BOARD_PYTHON} softmax_regression_benchmark.py" ""
    LABELS cpu softmax-regression)
coral_add_board_test(imprinting
    "${BOARD_PYTHON} imprinting_benchmark.py" ""
    LABELS edgetpu imprinting)
coral_add_board_test(online-imprinting
    "${BOARD_PYTHON} online_imprinting_benchmark.py" ""
    LABELS edgetpu imprinting)
