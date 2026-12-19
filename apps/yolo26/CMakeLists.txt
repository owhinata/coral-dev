cmake_minimum_required(VERSION 3.19)
project(yolo26 NONE)

# YOLO26n for the Edge TPU: rebuilds the Ultralytics model as one int8 TFLite model on the PC
# (convs and both attentions, all mapped to the Edge TPU), compiles it and deploys it to the board.
#
#   cmake --build <dir>                         # venv, dataset, convert, compile
#   cmake --build <dir> --target evaluate       # COCO mAP on the PC
#   cmake --build <dir> --target deploy         # models + scripts to the board
#   cmake --build <dir> --target run            # detect objects in a sample image on the Edge TPU
#   cmake --build <dir> --target deploy-eval    # 500 validation images to the board
#   cmake --build <dir> --target evaluate-board # COCO mAP of the Edge TPU on those images
#
# Ultralytics and its weights are AGPL-3.0, and so are the models built from them. They are
# created in the build directory only; do not check them in.

set(WORK ${CMAKE_CURRENT_BINARY_DIR})
set(SRC ${CMAKE_CURRENT_SOURCE_DIR}/src)
set(VENV ${WORK}/venv)
set(PY ${VENV}/bin/python)
set(DATA ${WORK}/data)
set(SIZE 480 CACHE STRING "Model input size (a multiple of 32)")
set(NAME yolo26n_${SIZE})
set(WEIGHTS ${WORK}/yolo26n.pt)
# Optional: a checkpoint fine-tuned with src/qat.py on a GPU machine. When set, a second model
# (${NAME_QAT}) is converted, compiled, deployed and tested next to the default one.
set(QAT_WEIGHTS "" CACHE FILEPATH "Checkpoint from src/qat.py (optional)")
set(NAME_QAT ${NAME}_qat)
# YOLO26n-pose (people and their 17 keypoints), for the AIGym app
set(NAME_POSE yolo26n-pose_${SIZE})
set(WEIGHTS_POSE ${WORK}/yolo26n-pose.pt)

# Edge TPU Compiler 16.0, downloaded into the build directory
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/edgetpu-compiler.cmake)
set(COMPILER ${EDGETPU_COMPILER})

set(COCO_URL https://huggingface.co/datasets/detection-datasets/coco/resolve/main/data)
set(COCO_VAL val-00000-of-00002-c4f2e391ee4aba11.parquet val-00001-of-00002-7af5414a3b178949.parquet)
set(COCO_TRAIN train-00005-of-00040-29ccfc8f52cfc9cb.parquet)
set(COCO_ANNOTATIONS_URL http://images.cocodataset.org/annotations/annotations_trainval2017.zip)
set(TEST_DATA_URL https://github.com/google-coral/test_data/raw/master)

# --- Sample image (small, fetched at configure time) ---
set(SAMPLE grace_hopper.bmp)
if(NOT EXISTS "${WORK}/${SAMPLE}")
    message(STATUS "Downloading ${SAMPLE} ...")
    file(DOWNLOAD "${TEST_DATA_URL}/${SAMPLE}" "${WORK}/${SAMPLE}")
endif()

# A 2-second clip of people walking (Ultralytics' Solutions test video), for the counter's and blurrer's tests
set(COUNTER_VIDEO counter_demo.mp4)
if(NOT EXISTS "${WORK}/${COUNTER_VIDEO}")
    message(STATUS "Downloading ${COUNTER_VIDEO} ...")
    file(DOWNLOAD https://github.com/ultralytics/assets/releases/download/v0.0.0/solutions_ci_demo.mp4
         "${WORK}/${COUNTER_VIDEO}"
         EXPECTED_HASH SHA256=a8b0df3073740f808aa0aca3cff7787140837bfa24e01c934ba2cca474fd03cc)
endif()

# A 2-second clip of one push-up (Ultralytics' AIGym test video), for the workout counter's test
set(POSE_VIDEO pose_demo.mp4)
if(NOT EXISTS "${WORK}/${POSE_VIDEO}")
    message(STATUS "Downloading ${POSE_VIDEO} ...")
    file(DOWNLOAD https://github.com/ultralytics/assets/releases/download/v0.0.0/solution_ci_pose_demo.mp4
         "${WORK}/${POSE_VIDEO}"
         EXPECTED_HASH SHA256=5fa0c84cb69b279e40dceaa4c726016e58f3fa2da011e3c40b935096f59b0cbf)
endif()

# --- Conversion environment ---
add_custom_command(OUTPUT ${VENV}/.ready
    COMMAND python3 -m venv ${VENV}
    COMMAND ${VENV}/bin/pip install --quiet -r ${CMAKE_CURRENT_SOURCE_DIR}/requirements.txt
    COMMAND ${CMAKE_COMMAND} -E touch ${VENV}/.ready
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/requirements.txt
    COMMENT "Creating the conversion environment (downloads PyTorch and TensorFlow)")

# --- Calibration / evaluation data: COCO 2017 (1.5 GB download) ---
set(_val "")
set(_shards "")
foreach(shard ${COCO_VAL} ${COCO_TRAIN})
    add_custom_command(OUTPUT ${DATA}/${shard}
        COMMAND ${CMAKE_COMMAND} -E make_directory ${DATA}
        COMMAND curl -fsSL -o ${DATA}/${shard}.part ${COCO_URL}/${shard}
        COMMAND ${CMAKE_COMMAND} -E rename ${DATA}/${shard}.part ${DATA}/${shard}
        COMMENT "Downloading ${shard}")
    list(APPEND _shards ${DATA}/${shard})
endforeach()
foreach(shard ${COCO_VAL})
    list(APPEND _val ${DATA}/${shard})
endforeach()
set(DATA_FILES ${DATA}/calib${SIZE}_uint8.npy ${DATA}/val${SIZE}_uint8.npy ${DATA}/val${SIZE}_meta.npy
               ${DATA}/board${SIZE}_uint8.npy)
add_custom_command(OUTPUT ${DATA_FILES}
    COMMAND ${PY} ${SRC}/prepare_data.py --val ${_val} --train ${DATA}/${COCO_TRAIN} --size ${SIZE} --out ${DATA}
    DEPENDS ${VENV}/.ready ${_shards} ${SRC}/prepare_data.py ${SRC}/yolo26.py
    COMMENT "Preparing calibration / evaluation data")
set(ANNOTATIONS ${DATA}/annotations/instances_val2017.json ${DATA}/annotations/person_keypoints_val2017.json)
add_custom_command(OUTPUT ${ANNOTATIONS}
    COMMAND ${CMAKE_COMMAND} -E make_directory ${DATA}
    COMMAND curl -fsSL -o ${DATA}/annotations.zip ${COCO_ANNOTATIONS_URL}
    COMMAND ${CMAKE_COMMAND} -E chdir ${DATA} unzip -q -o annotations.zip annotations/instances_val2017.json
            annotations/person_keypoints_val2017.json
    COMMAND ${CMAKE_COMMAND} -E rm -f ${DATA}/annotations.zip
    COMMAND ${CMAKE_COMMAND} -E touch ${ANNOTATIONS}
    COMMENT "Downloading the COCO annotations")

# --- Convert and compile for the Edge TPU ---

set(CONVERT_SOURCES ${SRC}/convert.py ${SRC}/model.py ${SRC}/onnx_tf.py)
set(MODEL_FILES "")
set(DEPLOY_MODELS "")

# yolo26_add_model(<name> <weights> [convert.py arguments...]): <name>.tflite (int8, attentions
# included), its Edge TPU version and <name>.json.
function(yolo26_add_model name weights)
    set(cpu ${WORK}/${name}.tflite)
    set(tpu ${WORK}/${name}_edgetpu.tflite)
    # ultralytics downloads the weights and keeps its settings in the working directory
    add_custom_command(OUTPUT ${cpu} ${WORK}/${name}.json
        COMMAND ${PY} ${SRC}/convert.py --weights ${weights} --calib ${DATA}/calib${SIZE}_uint8.npy
                --out ${WORK}/${name} ${ARGN}
        WORKING_DIRECTORY ${WORK}
        DEPENDS ${VENV}/.ready ${DATA}/calib${SIZE}_uint8.npy ${CONVERT_SOURCES} ${QAT_WEIGHTS}
        COMMENT "Converting ${name} to int8 TFLite")
    add_custom_command(OUTPUT ${tpu}
        COMMAND ${COMPILER} -s -o ${WORK} ${cpu}
        DEPENDS ${COMPILER} ${cpu}
        COMMENT "Compiling ${name} for the Edge TPU")
    set(deploy "${WORK}/${name}.json:${name}.json" "${cpu}:${name}.tflite" "${tpu}:${name}_edgetpu.tflite")
    set(MODEL_FILES ${MODEL_FILES} ${cpu} ${tpu} ${WORK}/${name}.json PARENT_SCOPE)
    set(DEPLOY_MODELS ${DEPLOY_MODELS} ${deploy} PARENT_SCOPE)
endfunction()

yolo26_add_model(${NAME} ${WEIGHTS})
if(QAT_WEIGHTS)
    yolo26_add_model(${NAME_QAT} ${WEIGHTS} --qat ${QAT_WEIGHTS})
endif()
yolo26_add_model(${NAME_POSE} ${WEIGHTS_POSE})

add_custom_target(model ALL DEPENDS ${MODEL_FILES})

# Optional: the head detector, trained and converted by hand (see the guide, "Training a head detector").
# When its files are in <build>/head at configure time, they are deployed and tested too.
set(NAME_HEAD yolo26n-head_${SIZE})
set(HEAD_MODEL OFF)
if(EXISTS ${WORK}/head/${NAME_HEAD}_edgetpu.tflite)
    set(HEAD_MODEL ON)
    list(APPEND DEPLOY_MODELS "${WORK}/head/${NAME_HEAD}.json:${NAME_HEAD}.json"
         "${WORK}/head/${NAME_HEAD}.tflite:${NAME_HEAD}.tflite"
         "${WORK}/head/${NAME_HEAD}_edgetpu.tflite:${NAME_HEAD}_edgetpu.tflite")
endif()

# --- Accuracy on the PC (all 4952 validation images, a few minutes) ---
set(EVAL_DATA ${DATA}/val${SIZE}_uint8.npy ${ANNOTATIONS})
set(EVALUATE_COMMANDS COMMAND ${PY} ${SRC}/evaluate.py ${WORK}/${NAME} --data ${DATA}
                      COMMAND ${PY} ${SRC}/evaluate.py ${WORK}/${NAME_POSE} --data ${DATA})
if(QAT_WEIGHTS)
    list(APPEND EVALUATE_COMMANDS COMMAND ${PY} ${SRC}/evaluate.py ${WORK}/${NAME_QAT} --data ${DATA})
endif()
add_custom_target(evaluate
    ${EVALUATE_COMMANDS}
    DEPENDS model ${EVAL_DATA}
    USES_TERMINAL)

# --- Deploy ---
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

set(DEPLOY_DIR /home/mendel/work/yolo26)
set(BOARD_PYTHON /home/mendel/.litert/bin/python CACHE STRING
    "Python interpreter on the board (venv with PyCoral)")

coral_add_deploy_target(
    DEPLOY_DIR ${DEPLOY_DIR}
    DEPENDS model
    FILES ${DEPLOY_MODELS}
          "${WORK}/${SAMPLE}:${SAMPLE}"
          "${SRC}/yolo26.py:yolo26.py"
          "${SRC}/detect.py:detect.py"
          "${SRC}/coco.py:coco.py"
          "${SRC}/board_eval.py:board_eval.py"
          "${SRC}/edgetpuvision_detect.py:edgetpuvision_detect.py"
          "${SRC}/edgetpuvision_counter.py:edgetpuvision_counter.py"
          "${SRC}/tracker.py:tracker.py"
          "${SRC}/counter.py:counter.py"
          "${SRC}/object_blurrer.py:object_blurrer.py"
          "${SRC}/head_faces.py:head_faces.py"
          "${SRC}/faces.py:faces.py"
          "${SRC}/edgetpuvision_gym.py:edgetpuvision_gym.py"
          "${SRC}/gym.py:gym.py"
          "${WORK}/${POSE_VIDEO}:${POSE_VIDEO}"
          "${WORK}/${COUNTER_VIDEO}:${COUNTER_VIDEO}"
)

# The first 500 validation images (about 150 MB), only needed for the accuracy test.
add_custom_target(deploy-eval
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}" "CORAL_DEPLOY_DIR=${DEPLOY_DIR}"
            ${_CORAL_SCRIPTS_DIR}/deploy.sh "${DATA}/board${SIZE}_uint8.npy:board${SIZE}_uint8.npy"
    DEPENDS ${DATA}/board${SIZE}_uint8.npy
    USES_TERMINAL)

# Absolute paths: the run target passes the command through make, which would split "cd ... &&".
set(DETECT "${BOARD_PYTHON} ${DEPLOY_DIR}/detect.py --input ${DEPLOY_DIR}/${SAMPLE}")
coral_add_run_target(COMMAND "${DETECT} --model ${DEPLOY_DIR}/${NAME} --output ${DEPLOY_DIR}/result.jpg")

# YOLO26n in edgetpuvision (camera -> Edge TPU -> HDMI display or browser) until Ctrl-C.
# edgetpuvision runs src/edgetpuvision_detect.py; deploy apps/edgetpuvision first
# (cmake --build build/edgetpuvision --target deploy). The fine-tuned model is used if it was built.
set(ETV "bash /home/mendel/work/edgetpuvision/edgetpuvision.sh ${DEPLOY_DIR}/edgetpuvision_detect.py")
set(ETV_MODEL ${DEPLOY_DIR}/${NAME})
if(QAT_WEIGHTS)
    set(ETV_MODEL ${DEPLOY_DIR}/${NAME_QAT})
endif()
add_custom_target(run-edgetpuvision
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${ETV} main --model ${ETV_MODEL}"
    USES_TERMINAL
    COMMENT "Running YOLO26n in edgetpuvision on Coral Dev Board (HDMI)")
add_dependencies(run-edgetpuvision deploy)
# Streamed to a browser: http://<board>:4664/
add_custom_target(run-edgetpuvision-server
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${ETV} main_server --model ${ETV_MODEL}"
    USES_TERMINAL
    COMMENT "Running YOLO26n in edgetpuvision's streaming server on Coral Dev Board")
add_dependencies(run-edgetpuvision-server deploy)

# Counting objects that cross a line (like Ultralytics' ObjectCounter), shown the same two ways.
# Pass other options by calling edgetpuvision.sh directly, e.g. --line 0,0.5,1,0.5 --filter person.
set(ETV_COUNTER "bash /home/mendel/work/edgetpuvision/edgetpuvision.sh ${DEPLOY_DIR}/edgetpuvision_counter.py")
add_custom_target(run-counter
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${ETV_COUNTER} main --model ${ETV_MODEL}"
    USES_TERMINAL
    COMMENT "Running the YOLO26n object counter on Coral Dev Board (HDMI)")
add_dependencies(run-counter deploy)
add_custom_target(run-counter-server
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${ETV_COUNTER} main_server --model ${ETV_MODEL}"
    USES_TERMINAL
    COMMENT "Running the YOLO26n object counter's streaming server on Coral Dev Board")
add_dependencies(run-counter-server deploy)

# Hiding people with a mosaic before the video is encoded (like Ultralytics' ObjectBlurrer):
# its own pipelines, with edgetpuvision's streaming server only. Browser: http://<board>:4664/
set(BLUR "bash /home/mendel/work/edgetpuvision/edgetpuvision.sh ${DEPLOY_DIR}/object_blurrer.py")
add_custom_target(run-blur-server
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${BLUR} main_server --model ${ETV_MODEL}"
    USES_TERMINAL
    COMMENT "Running the YOLO26n object blurrer's streaming server on Coral Dev Board")
add_dependencies(run-blur-server deploy)

# Cartoon faces over the heads, with the blurrer's pipelines. Browser: http://<board>:4664/
set(FACES "bash /home/mendel/work/edgetpuvision/edgetpuvision.sh ${DEPLOY_DIR}/head_faces.py")
if(HEAD_MODEL)
    add_custom_target(run-faces-server
        COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
                ${_CORAL_SCRIPTS_DIR}/run.sh "${FACES} main_server --model ${DEPLOY_DIR}/${NAME_HEAD}"
        USES_TERMINAL
        COMMENT "Running the head faces' streaming server on Coral Dev Board")
    add_dependencies(run-faces-server deploy)
endif()

# Counting workout repetitions from the pose (like Ultralytics' AIGym), shown the same two ways.
# Pass other options by calling edgetpuvision.sh directly, e.g. --kpts 5,7,9 for the left arm.
set(ETV_GYM "bash /home/mendel/work/edgetpuvision/edgetpuvision.sh ${DEPLOY_DIR}/edgetpuvision_gym.py")
add_custom_target(run-gym
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${ETV_GYM} main --model ${DEPLOY_DIR}/${NAME_POSE}"
    USES_TERMINAL
    COMMENT "Running the YOLO26n-pose workout counter on Coral Dev Board (HDMI)")
add_dependencies(run-gym deploy)
add_custom_target(run-gym-server
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}"
            ${_CORAL_SCRIPTS_DIR}/run.sh "${ETV_GYM} main_server --model ${DEPLOY_DIR}/${NAME_POSE}"
    USES_TERMINAL
    COMMENT "Running the YOLO26n-pose workout counter's streaming server on Coral Dev Board")
add_dependencies(run-gym-server deploy)

# mAP of the Edge TPU: the board prints its detections, the PC scores them. Needs deploy-eval.
set(BOARD_EVAL "${BOARD_PYTHON} ${DEPLOY_DIR}/board_eval.py")
set(BOARD_COMMANDS
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}" ${_CORAL_SCRIPTS_DIR}/run.sh
            "${BOARD_EVAL} ${DEPLOY_DIR}/${NAME} ${DEPLOY_DIR}/board${SIZE}_uint8.npy" > ${WORK}/board_${NAME}.txt
    COMMAND ${PY} ${SRC}/evaluate.py --data ${DATA} --detections ${WORK}/board_${NAME}.txt)
if(QAT_WEIGHTS)
    list(APPEND BOARD_COMMANDS
        COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}" ${_CORAL_SCRIPTS_DIR}/run.sh
                "${BOARD_EVAL} ${DEPLOY_DIR}/${NAME_QAT} ${DEPLOY_DIR}/board${SIZE}_uint8.npy" > ${WORK}/board_${NAME_QAT}.txt
        COMMAND ${PY} ${SRC}/evaluate.py --data ${DATA} --detections ${WORK}/board_${NAME_QAT}.txt)
endif()
list(APPEND BOARD_COMMANDS
    COMMAND ${CMAKE_COMMAND} -E env "CORAL_IP=${CORAL_IP}" ${_CORAL_SCRIPTS_DIR}/run.sh
            "${BOARD_EVAL} ${DEPLOY_DIR}/${NAME_POSE} ${DEPLOY_DIR}/board${SIZE}_uint8.npy" > ${WORK}/board_${NAME_POSE}.txt
    COMMAND ${PY} ${SRC}/evaluate.py --data ${DATA} --detections ${WORK}/board_${NAME_POSE}.txt)
add_custom_target(evaluate-board
    ${BOARD_COMMANDS}
    DEPENDS ${VENV}/.ready ${DATA}/val${SIZE}_meta.npy ${ANNOTATIONS}
    USES_TERMINAL)

# --- Tests (ctest) ---
enable_testing()

add_test(NAME detect-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${DETECT} --model ${DEPLOY_DIR}/${NAME}")
set_tests_properties(detect-edgetpu PROPERTIES LABELS "edgetpu" PASS_REGULAR_EXPRESSION "person: 0")

add_test(NAME detect-cpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${DETECT} --model ${DEPLOY_DIR}/${NAME} --cpu")
set_tests_properties(detect-cpu PROPERTIES LABELS "cpu" PASS_REGULAR_EXPRESSION "person: 0")

# Headless for 10 s; needs apps/edgetpuvision deployed.
add_test(NAME edgetpuvision
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "ETV_DURATION=10 ${ETV} main --model ${ETV_MODEL} --displaymode none --print")
set_tests_properties(edgetpuvision PROPERTIES
    LABELS "edgetpu;camera;gpu"
    PASS_REGULAR_EXPRESSION "Inference \\(rate=[1-9]")

# The counter on the test video, without a display. The people there walk up and down, so the
# line is the horizontal one across the middle instead of the default vertical one.
add_test(NAME counter
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "${ETV_COUNTER} main --model ${ETV_MODEL} --source ${DEPLOY_DIR}/${COUNTER_VIDEO} --displaymode none --print --line 0,0.5,1,0.5")
set_tests_properties(counter PROPERTIES
    LABELS "edgetpu;gpu"
    PASS_REGULAR_EXPRESSION "(IN|OUT) #[0-9]+ person")

add_test(NAME detect-pose-edgetpu
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${DETECT} --model ${DEPLOY_DIR}/${NAME_POSE}")
set_tests_properties(detect-pose-edgetpu PROPERTIES
    LABELS "edgetpu;pose" PASS_REGULAR_EXPRESSION "person: 0.[0-9]+ .*, ([5-9]|1[0-7]) of 17 keypoints visible")

# One push-up in Ultralytics' AIGym test video (Ultralytics' AIGym also counts 1)
add_test(NAME gym
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "${ETV_GYM} main --model ${DEPLOY_DIR}/${NAME_POSE} --source ${DEPLOY_DIR}/${POSE_VIDEO} --displaymode none --print")
set_tests_properties(gym PROPERTIES
    LABELS "edgetpu;gpu;pose"
    PASS_REGULAR_EXPRESSION "COUNT id:[0-9]+ 1")

# Mosaics the people in the same video and writes ~/work/yolo26/blur_result.mp4 on the board.
add_test(NAME blur
    COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
            "${BLUR} main --model ${ETV_MODEL} --source ${DEPLOY_DIR}/${COUNTER_VIDEO} --output ${DEPLOY_DIR}/blur_result.mp4")
set_tests_properties(blur PROPERTIES
    LABELS "edgetpu;gpu"
    PASS_REGULAR_EXPRESSION "frames 62, frames with hidden objects [1-9]")

# Faces on the people in the same video; writes ~/work/yolo26/faces_result.mp4 on the board.
if(HEAD_MODEL)
    add_test(NAME faces
        COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh
                "${FACES} main --model ${DEPLOY_DIR}/${NAME_HEAD} --source ${DEPLOY_DIR}/${COUNTER_VIDEO} --output ${DEPLOY_DIR}/faces_result.mp4")
    set_tests_properties(faces PROPERTIES
        LABELS "edgetpu;gpu;head"
        PASS_REGULAR_EXPRESSION "frames 62, frames with hidden objects [1-9]")
endif()

if(QAT_WEIGHTS)
    add_test(NAME detect-qat-edgetpu
        COMMAND ${_CORAL_SCRIPTS_DIR}/run.sh "${DETECT} --model ${DEPLOY_DIR}/${NAME_QAT}")
    set_tests_properties(detect-qat-edgetpu PROPERTIES LABELS "edgetpu;qat" PASS_REGULAR_EXPRESSION "person: 0")
endif()
