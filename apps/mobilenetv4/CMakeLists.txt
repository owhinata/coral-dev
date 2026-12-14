cmake_minimum_required(VERSION 3.16)
project(mobilenetv4 NONE)

# MobileNetV4 Conv-S for the Edge TPU: converts timm's pretrained model to an int8 TFLite
# model on the PC, compiles it for the Edge TPU and deploys it to the board.
#
#   cmake --build <dir>                    # venv, dataset, convert, compile
#   cmake --build <dir> --target evaluate  # accuracy on the PC
#   cmake --build <dir> --target deploy    # models + scripts to the board
#   cmake --build <dir> --target run       # classify a sample image on the Edge TPU
#
# The models this produces are also checked in under models/:
#   cmake --build <dir> --target deploy-prebuilt   # copy those to the board, no conversion

set(WORK ${CMAKE_CURRENT_BINARY_DIR})
set(SRC ${CMAKE_CURRENT_SOURCE_DIR}/src)
set(VENV ${WORK}/venv)
set(PY ${VENV}/bin/python)
set(DATA ${WORK}/data)
set(NAME mobilenetv4_conv_small_quant)
set(EQ_ALPHA 0.5 CACHE STRING "Channel equalisation strength (0 disables it)")
# Optional: a checkpoint fine-tuned with src/qat.py on a GPU machine. When set, a second model
# (${NAME_QAT}) is converted, compiled, deployed and tested next to the default one.
set(QAT_WEIGHTS "" CACHE FILEPATH "Checkpoint from src/qat.py (optional)")
set(NAME_QAT mobilenetv4_conv_small_qat_quant)

# The Edge TPU compiler is no longer distributed through apt (the Coral repository is gone).
# The archived google-coral/edgetpu repository still carries version 14.1.
set(EDGETPU_REPO https://github.com/google-coral/edgetpu.git)
set(EDGETPU_COMMIT 5020de9386ff370dcc1f63291a2d0f98eeb98adb)
set(COMPILER ${WORK}/edgetpu/compiler/x86_64/edgetpu_compiler)

set(IMAGENETV2_URL
    https://huggingface.co/datasets/vaishaal/ImageNetV2/resolve/main/imagenetv2-matched-frequency.tar.gz)
set(TEST_DATA_URL https://github.com/google-coral/test_data/raw/master)

# --- Sample image and labels (small, fetched at configure time) ---
foreach(file parrot.jpg imagenet_labels.txt)
    if(NOT EXISTS "${WORK}/${file}")
        message(STATUS "Downloading ${file} ...")
        file(DOWNLOAD "${TEST_DATA_URL}/${file}" "${WORK}/${file}")
    endif()
endforeach()
# Coral's label file starts with "background"; this model has the plain 1000 classes.
file(STRINGS "${WORK}/imagenet_labels.txt" _labels)
list(REMOVE_AT _labels 0)
list(JOIN _labels "\n" _labels)
file(WRITE "${WORK}/imagenet_labels_1000.txt" "${_labels}\n")

# --- Conversion environment ---
add_custom_command(OUTPUT ${VENV}/.ready
    COMMAND python3 -m venv ${VENV}
    COMMAND ${VENV}/bin/pip install --quiet -r ${CMAKE_CURRENT_SOURCE_DIR}/requirements.txt
    COMMAND ${CMAKE_COMMAND} -E touch ${VENV}/.ready
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/requirements.txt
    COMMENT "Creating the conversion environment (downloads PyTorch and TensorFlow)")

# --- Calibration / evaluation data: ImageNetV2 (1.2 GB download) ---
add_custom_command(OUTPUT ${DATA}/calib_uint8.npy ${DATA}/eval_uint8.npy ${DATA}/eval_labels.npy
                          ${DATA}/board_uint8.npy ${DATA}/board_labels.npy
    COMMAND ${CMAKE_COMMAND} -E make_directory ${DATA}
    COMMAND curl -fsSL -o ${DATA}/imagenetv2.tar ${IMAGENETV2_URL}
    COMMAND tar -xf ${DATA}/imagenetv2.tar -C ${DATA}
    COMMAND ${PY} ${SRC}/prepare_data.py ${DATA}/imagenetv2-matched-frequency-format-val ${DATA}
    COMMAND ${CMAKE_COMMAND} -E rm -rf ${DATA}/imagenetv2.tar ${DATA}/imagenetv2-matched-frequency-format-val
    DEPENDS ${VENV}/.ready ${SRC}/prepare_data.py
    COMMENT "Downloading ImageNetV2 and preparing calibration / evaluation data")

# --- Convert ---
add_custom_command(OUTPUT ${WORK}/${NAME}.tflite
    COMMAND ${PY} ${SRC}/convert.py --calib ${DATA}/calib_uint8.npy --alpha ${EQ_ALPHA}
            --out ${WORK}/${NAME}.tflite --work ${WORK}/convert
    DEPENDS ${VENV}/.ready ${DATA}/calib_uint8.npy ${SRC}/convert.py
    COMMENT "Converting MobileNetV4 Conv-S to int8 TFLite")

# --- Compile for the Edge TPU ---
add_custom_command(OUTPUT ${COMPILER}
    COMMAND ${CMAKE_COMMAND} -E rm -rf ${WORK}/edgetpu
    COMMAND git clone --quiet --filter=blob:none --sparse ${EDGETPU_REPO} ${WORK}/edgetpu
    COMMAND git -C ${WORK}/edgetpu sparse-checkout set compiler
    COMMAND git -C ${WORK}/edgetpu checkout --quiet ${EDGETPU_COMMIT}
    COMMENT "Fetching the Edge TPU compiler")
add_custom_command(OUTPUT ${WORK}/${NAME}_edgetpu.tflite
    COMMAND ${COMPILER} -s -o ${WORK} ${WORK}/${NAME}.tflite
    DEPENDS ${COMPILER} ${WORK}/${NAME}.tflite
    COMMENT "Compiling for the Edge TPU")

set(MODEL_FILES ${WORK}/${NAME}.tflite ${WORK}/${NAME}_edgetpu.tflite)
if(QAT_WEIGHTS)
    add_custom_command(OUTPUT ${WORK}/${NAME_QAT}.tflite
        COMMAND ${PY} ${SRC}/convert.py --calib ${DATA}/calib_uint8.npy --weights ${QAT_WEIGHTS}
                --out ${WORK}/${NAME_QAT}.tflite --work ${WORK}/convert-qat
        DEPENDS ${VENV}/.ready ${DATA}/calib_uint8.npy ${SRC}/convert.py ${SRC}/qat.py ${QAT_WEIGHTS}
        COMMENT "Converting the fine-tuned MobileNetV4 Conv-S to int8 TFLite")
    add_custom_command(OUTPUT ${WORK}/${NAME_QAT}_edgetpu.tflite
        COMMAND ${COMPILER} -s -o ${WORK} ${WORK}/${NAME_QAT}.tflite
        DEPENDS ${COMPILER} ${WORK}/${NAME_QAT}.tflite
        COMMENT "Compiling the fine-tuned model for the Edge TPU")
    list(APPEND MODEL_FILES ${WORK}/${NAME_QAT}.tflite ${WORK}/${NAME_QAT}_edgetpu.tflite)
endif()

add_custom_target(model ALL DEPENDS ${MODEL_FILES})

# --- Accuracy on the PC ---
set(EVALUATE ${PY} ${SRC}/evaluate.py --threads 8 --images ${DATA}/eval_uint8.npy --labels ${DATA}/eval_labels.npy)
set(EVALUATE_COMMANDS COMMAND ${EVALUATE} ${WORK}/${NAME}.tflite)
if(QAT_WEIGHTS)
    list(APPEND EVALUATE_COMMANDS COMMAND ${EVALUATE} ${WORK}/${NAME_QAT}.tflite)
endif()
add_custom_target(evaluate
    ${EVALUATE_COMMANDS}
    DEPENDS model ${DATA}/eval_uint8.npy
    USES_TERMINAL)

# --- Deploy ---
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

set(DEPLOY_DIR /home/mendel/work/mobilenetv4)
set(BOARD_PYTHON /home/mendel/.litert/bin/python CACHE STRING
    "Python interpreter on the board (venv with PyCoral)")

set(DEPLOY_FILES
    "${WORK}/${NAME}.tflite:${NAME}.tflite"
    "${WORK}/${NAME}_edgetpu.tflite:${NAME}_edgetpu.tflite"
    "${WORK}/imagenet_labels_1000.txt:imagenet_labels_1000.txt"
    "${WORK}/parrot.jpg:parrot.jpg"
    "${SRC}/classify.py:classify.py"
    "${SRC}/evaluate.py:evaluate.py"
)
if(QAT_WEIGHTS)
    list(APPEND DEPLOY_FILES
        "${WORK}/${NAME_QAT}.tflite:${NAME_QAT}.tflite"
        "${WORK}/${NAME_QAT}_edgetpu.tflite:${NAME_QAT}_edgetpu.tflite")
endif()
coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    DEPENDS model
    FILES ${DEPLOY_FILES}
)

# The checked-in models, for boards set up without running the conversion on the PC.
set(PREBUILT ${CMAKE_CURRENT_SOURCE_DIR}/models)
add_custom_target(deploy-prebuilt
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}" "CORAL_DEPLOY_DIR=${DEPLOY_DIR}"
            ${_CORAL_SCRIPTS_DIR}/deploy.sh
            "${PREBUILT}/${NAME}.tflite:${NAME}.tflite"
            "${PREBUILT}/${NAME}_edgetpu.tflite:${NAME}_edgetpu.tflite"
            "${PREBUILT}/${NAME_QAT}.tflite:${NAME_QAT}.tflite"
            "${PREBUILT}/${NAME_QAT}_edgetpu.tflite:${NAME_QAT}_edgetpu.tflite"
            "${PREBUILT}/imagenet_labels_1000.txt:imagenet_labels_1000.txt"
            "${WORK}/parrot.jpg:parrot.jpg"
            "${SRC}/classify.py:classify.py"
            "${SRC}/evaluate.py:evaluate.py"
    USES_TERMINAL)

# The 2000-image evaluation subset (about 300 MB), only needed for the accuracy test.
add_custom_target(deploy-eval
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}" "CORAL_DEPLOY_DIR=${DEPLOY_DIR}"
            ${_CORAL_SCRIPTS_DIR}/deploy.sh
            "${DATA}/board_uint8.npy:board_uint8.npy" "${DATA}/board_labels.npy:board_labels.npy"
    DEPENDS ${DATA}/board_uint8.npy
    USES_TERMINAL)

# Absolute paths: the run target passes the command through make, which would split "cd ... &&".
set(CLASSIFY "${BOARD_PYTHON} ${DEPLOY_DIR}/classify.py --labels ${DEPLOY_DIR}/imagenet_labels_1000.txt --input ${DEPLOY_DIR}/parrot.jpg")
coral_add_run_target(COMMAND "${CLASSIFY} --model ${DEPLOY_DIR}/${NAME}_edgetpu.tflite")

# --- Tests (ctest) ---
enable_testing()

add_test(NAME classify-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${CLASSIFY} --model ${DEPLOY_DIR}/${NAME}_edgetpu.tflite")
set_tests_properties(classify-edgetpu PROPERTIES LABELS "edgetpu" PASS_REGULAR_EXPRESSION "macaw")

add_test(NAME classify-cpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${CLASSIFY} --model ${DEPLOY_DIR}/${NAME}.tflite")
set_tests_properties(classify-cpu PROPERTIES LABELS "cpu" PASS_REGULAR_EXPRESSION "macaw")

# Needs `--target deploy-eval` first.
add_test(NAME accuracy-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "cd ${DEPLOY_DIR} && ${BOARD_PYTHON} evaluate.py ${NAME}_edgetpu.tflite --images board_uint8.npy --labels board_labels.npy")
set_tests_properties(accuracy-edgetpu PROPERTIES LABELS "edgetpu;accuracy" TIMEOUT 600)

if(QAT_WEIGHTS)
    add_test(NAME classify-qat-edgetpu
        COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${CLASSIFY} --model ${DEPLOY_DIR}/${NAME_QAT}_edgetpu.tflite")
    set_tests_properties(classify-qat-edgetpu PROPERTIES LABELS "edgetpu;qat" PASS_REGULAR_EXPRESSION "macaw")

    add_test(NAME accuracy-qat-edgetpu
        COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
                "cd ${DEPLOY_DIR} && ${BOARD_PYTHON} evaluate.py ${NAME_QAT}_edgetpu.tflite --images board_uint8.npy --labels board_labels.npy")
    set_tests_properties(accuracy-qat-edgetpu PROPERTIES LABELS "edgetpu;accuracy;qat" TIMEOUT 600)
endif()
