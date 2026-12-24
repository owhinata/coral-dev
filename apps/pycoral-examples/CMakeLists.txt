cmake_minimum_required(VERSION 3.16)
project(pycoral-examples NONE)

# --- Download models and test data from google-coral/test_data ---
set(DATA_DIR "${CMAKE_CURRENT_BINARY_DIR}/data")
set(DATA_BASE_URL "https://github.com/google-coral/test_data/raw/master")

file(MAKE_DIRECTORY ${DATA_DIR})

# Models (Edge TPU compiled)
set(MODELS
    mobilenet_v2_1.0_224_inat_bird_quant_edgetpu.tflite
    ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite
    deeplabv3_mnv2_pascal_quant_edgetpu.tflite
    movenet_single_pose_lightning_ptq_edgetpu.tflite
    ssd_mobilenet_v2_coco_quant_no_nms_edgetpu.tflite
    mobilenet_v1_1.0_224_quant_embedding_extractor_edgetpu.tflite
    mobilenet_v1_1.0_224_l2norm_quant_edgetpu.tflite
)

# Test data (images + labels)
set(TEST_DATA
    parrot.jpg
    inat_bird_labels.txt
    grace_hopper.bmp
    coco_labels.txt
    bird.bmp
    squat.bmp
    kite_and_cold.jpg
    sunflower.bmp
    cat.bmp
)

foreach(file ${MODELS} ${TEST_DATA})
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
install(FILES
    src/classify_image.py
    src/detect_image.py
    src/semantic_segmentation.py
    src/movenet_pose_estimation.py
    src/small_object_detection.py
    src/backprop_last_layer.py
    src/imprinting_learning.py
    DESTINATION .)
foreach(file ${MODELS} ${TEST_DATA})
    install(FILES "${DATA_DIR}/${file}" DESTINATION .)
endforeach()

# --- Deploy ---
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets()

# --- Training data download targets (run on board) ---
coral_add_board_run(download-flower-photos
    "curl -L http://download.tensorflow.org/example_images/flower_photos.tgz -o /tmp/flower_photos.tgz && tar xzf /tmp/flower_photos.tgz && rm /tmp/flower_photos.tgz")
coral_add_board_run(download-imprinting-data
    "wget -q https://dl.google.com/coral/sample_data/imprinting_data_script.tar.gz -O /tmp/imp.tar.gz && tar xzf /tmp/imp.tar.gz -C /tmp && /tmp/imprinting_data_script/download_imprinting_test_data.sh ${CORAL_BOARD_DIR}")

# --- Tests (ctest) ---
coral_add_board_test(classify-image
    "${BOARD_PYTHON} classify_image.py -m mobilenet_v2_1.0_224_inat_bird_quant_edgetpu.tflite -l inat_bird_labels.txt -i parrot.jpg" ""
    LABELS edgetpu classify)
coral_add_board_test(detect-image
    "${BOARD_PYTHON} detect_image.py -m ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite -l coco_labels.txt -i grace_hopper.bmp" ""
    LABELS edgetpu detect)
coral_add_board_test(semantic-segmentation
    "${BOARD_PYTHON} semantic_segmentation.py -m deeplabv3_mnv2_pascal_quant_edgetpu.tflite -i bird.bmp --keep_aspect_ratio" ""
    LABELS edgetpu segmentation)
coral_add_board_test(movenet-pose
    "${BOARD_PYTHON} movenet_pose_estimation.py -m movenet_single_pose_lightning_ptq_edgetpu.tflite -i squat.bmp" ""
    LABELS edgetpu pose)
coral_add_board_test(small-object-detection
    "${BOARD_PYTHON} small_object_detection.py -m ssd_mobilenet_v2_coco_quant_no_nms_edgetpu.tflite -l coco_labels.txt -i kite_and_cold.jpg --tile_sizes 1352x900,500x500,250x250" ""
    LABELS edgetpu detect)
# These two need the training data: the targets download-flower-photos and download-imprinting-data.
coral_add_board_test(backprop-last-layer
    "${BOARD_PYTHON} backprop_last_layer.py --embedding_extractor_path mobilenet_v1_1.0_224_quant_embedding_extractor_edgetpu.tflite --data_dir flower_photos --output_dir output" ""
    LABELS edgetpu transfer-learning)
coral_add_board_test(imprinting-learning
    "${BOARD_PYTHON} imprinting_learning.py --model_path mobilenet_v1_1.0_224_l2norm_quant_edgetpu.tflite --data open_image_v4_subset --output retrained_imprinting.tflite" ""
    LABELS edgetpu transfer-learning)
