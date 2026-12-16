# Included into LiteRT's tflite/c project (CMAKE_PROJECT_tensorflow-lite-c_INCLUDE, see
# build.sh litert). Upstream builds libtensorflowlite_c.so without a version in its soname;
# installed system-wide it gets one: libtensorflowlite_c.so.2 (the C API is stable within 2.x).
# The target is defined after project(), so the properties are set at the end of the directory.
cmake_language(DEFER DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" CALL
    set_target_properties tensorflowlite_c PROPERTIES VERSION "${LITERT_VERSION}" SOVERSION 2)
