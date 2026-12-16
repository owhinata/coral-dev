# Edge TPU userspace stack built against LiteRT, for the Coral Dev Board (Debian 13 arm64):
#   - LiteRT (TensorFlow Lite) v2.4.2 with XNNPACK, as a static library
#   - libedgetpu.so.1 (std = USB throttled, max = direct)
#   - PyCoral native extension (_pywrap_coral) for CPython 3.13, and its wheels
#   - LiteRT's C API as libtensorflowlite_c.so.2, for C/C++ apps
#   - benchmark_model (target benchmark, not built by default; apps/litert-benchmark builds it)
# and the .deb packages, unpacked into a sysroot for linking apps (cmake/coral-edgetpu.cmake).
#
#   cmake -G Ninja -B build/edgetpu -S edgetpu \
#       -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
#   cmake --build build/edgetpu                     # -> build/edgetpu/{dist,sysroot}
#   cmake --build build/edgetpu --target benchmark  # -> build/edgetpu/tools/benchmark_model
#
# The compilers run in the builder image (cmake/toolchain-coral-aarch64.cmake), and so do the
# tools used during the build (flatc for the build machine, Python, dpkg; cmake/docker/run).
#
# The LiteRT sources include each other as "tflite/...". libedgetpu / libcoral / pycoral still
# use the historical "tensorflow/lite/..." paths, so a symlink shim provides that prefix.
cmake_minimum_required(VERSION 3.25)
# Only the flags of the build type (Release: -O3 -DNDEBUG), not the toolchain's -Wall -O2 -g
# for apps: LiteRT and its dependencies would warn a lot and carry debug info.
set(CMAKE_C_FLAGS "" CACHE STRING "")
set(CMAKE_CXX_FLAGS "" CACHE STRING "")
project(edgetpu-litert C CXX)

if(NOT CMAKE_SYSTEM_PROCESSOR STREQUAL "aarch64")
  message(FATAL_ERROR "Configure with "
                      "-DCMAKE_TOOLCHAIN_FILE=<repo>/cmake/toolchain-coral-aarch64.cmake")
endif()

get_filename_component(REPO_DIR "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)
set(RUN "${REPO_DIR}/cmake/docker/run")   # runs a command in the builder container

# --- Sources (versions.env, fetched into edgetpu/src) -----------------------
include("${CMAKE_CURRENT_LIST_DIR}/cmake/fetch.cmake")
set(EDGETPU_SRC_DIR "${CMAKE_CURRENT_LIST_DIR}/src")
edgetpu_read_versions("${CMAKE_CURRENT_LIST_DIR}/versions.env")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
  "${CMAKE_CURRENT_LIST_DIR}/versions.env")
edgetpu_fetch(LiteRT "${LITERT_REPO}" "refs/tags/${LITERT_TAG}")
edgetpu_fetch(libedgetpu "${LIBEDGETPU_REPO}" "${LIBEDGETPU_COMMIT}")
edgetpu_fetch(libcoral "${LIBCORAL_REPO}" "${LIBCORAL_COMMIT}")
edgetpu_fetch(pycoral "${PYCORAL_REPO}" "${PYCORAL_COMMIT}")

set(LITERT_DIR "${EDGETPU_SRC_DIR}/LiteRT")
set(LIBEDGETPU_DIR "${EDGETPU_SRC_DIR}/libedgetpu")
set(LIBCORAL_DIR "${EDGETPU_SRC_DIR}/libcoral")
set(PYCORAL_DIR "${EDGETPU_SRC_DIR}/pycoral")
# Paths inside the builder image
set(PYTHON_INCLUDE_DIR "/usr/include/python3.13" CACHE PATH "")
set(NUMPY_INCLUDE_DIR "/opt/numpy/numpy/_core/include" CACHE PATH "")
set(PYTHON_EXT_SUFFIX ".cpython-313-aarch64-linux-gnu.so" CACHE STRING "")

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(BUILD_SHARED_LIBS OFF)

# --- flatc for the build machine ---------------------------------------------
# Built once at configure time with the image's native compilers. The host may have an older
# glibc than the image, so the binary runs in the container too: host-tools/flatc is a script
# that does that, and LiteRT finds it through TFLITE_HOST_TOOLS_DIR.
set(HOST_TOOLS_DIR "${CMAKE_BINARY_DIR}/host-tools")
set(HOST_FLATC "${HOST_TOOLS_DIR}/flatc")
if(NOT EXISTS "${HOST_FLATC}")
  set(_flatc_build "${CMAKE_BINARY_DIR}/host-flatc")
  message(STATUS "Building flatc for the build machine")
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -G Ninja
            -S "${LITERT_DIR}/tflite/tools/cmake/native_tools/flatbuffers" -B "${_flatc_build}"
            -DCMAKE_BUILD_TYPE=Release
            "-DCMAKE_C_COMPILER=${REPO_DIR}/cmake/docker/gcc"
            "-DCMAKE_CXX_COMPILER=${REPO_DIR}/cmake/docker/g++"
            "-DCMAKE_USER_MAKE_RULES_OVERRIDE=${REPO_DIR}/cmake/docker/rules-override.cmake"
    OUTPUT_QUIET RESULT_VARIABLE _rc)
  if(NOT _rc)
    execute_process(COMMAND "${CMAKE_COMMAND}" --build "${_flatc_build}" OUTPUT_QUIET RESULT_VARIABLE _rc)
  endif()
  file(GLOB_RECURSE _flatc "${_flatc_build}/*/flatc")
  list(FILTER _flatc EXCLUDE REGEX "/CMakeFiles/")
  if(_rc OR NOT _flatc)
    message(FATAL_ERROR "Building flatc for the build machine failed")
  endif()
  list(GET _flatc 0 _flatc)
  file(WRITE "${HOST_TOOLS_DIR}/flatc.tmp" "#!/bin/sh\nexec '${RUN}' '${_flatc}' \"$@\"\n")
  file(CHMOD "${HOST_TOOLS_DIR}/flatc.tmp" FILE_PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE)
  file(RENAME "${HOST_TOOLS_DIR}/flatc.tmp" "${HOST_FLATC}")
endif()

# --- LiteRT (TensorFlow Lite) as a static library --------------------------
# One build for everything: libedgetpu uses its headers, PyCoral and the C API link it, and
# benchmark_model is one of its tools. With XNNPACK, like the ai-edge-litert wheel.
set(TFLITE_ENABLE_XNNPACK ON CACHE BOOL "" FORCE)
set(TFLITE_ENABLE_GPU OFF CACHE BOOL "" FORCE)
set(TFLITE_ENABLE_NNAPI OFF CACHE BOOL "" FORCE)
set(TFLITE_ENABLE_BENCHMARK_MODEL ON CACHE BOOL "" FORCE)
set(TFLITE_HOST_TOOLS_DIR "${HOST_TOOLS_DIR}" CACHE PATH "" FORCE)
add_subdirectory("${LITERT_DIR}/tflite" tflite EXCLUDE_FROM_ALL)

set(SHIM_DIR "${CMAKE_BINARY_DIR}/shim")
file(MAKE_DIRECTORY "${SHIM_DIR}/tensorflow")
file(CREATE_LINK "${LITERT_DIR}/tflite" "${SHIM_DIR}/tensorflow/lite" SYMBOLIC)

# --- glog (static, used by libcoral) ---------------------------------------
include(FetchContent)
set(WITH_GFLAGS OFF CACHE BOOL "" FORCE)
set(WITH_GTEST OFF CACHE BOOL "" FORCE)
set(WITH_UNWIND OFF CACHE BOOL "" FORCE)
set(BUILD_TESTING OFF CACHE BOOL "" FORCE)
FetchContent_Declare(glog
  GIT_REPOSITORY https://github.com/google/glog.git
  GIT_TAG v0.6.0
  GIT_SHALLOW TRUE
  EXCLUDE_FROM_ALL)
FetchContent_MakeAvailable(glog)

# --- libedgetpu -------------------------------------------------------------
# Source list mirrors libedgetpu/makefile_build/Makefile.
set(GEN_DIR "${CMAKE_BINARY_DIR}/gen")
set(EDGETPU_GENERATED
  "${GEN_DIR}/executable/executable_generated.h"
  "${GEN_DIR}/api/driver_options_generated.h"
  "${GEN_DIR}/driver/usb/usb_latest_firmware.h")
add_custom_command(
  OUTPUT "${GEN_DIR}/executable/executable_generated.h"
  COMMAND "${HOST_FLATC}" --cpp --gen-object-api --force-empty --gen-mutable
          -o "${GEN_DIR}/executable" "${LIBEDGETPU_DIR}/executable/executable.fbs"
  DEPENDS "${LIBEDGETPU_DIR}/executable/executable.fbs")
add_custom_command(
  OUTPUT "${GEN_DIR}/api/driver_options_generated.h"
  COMMAND "${HOST_FLATC}" --cpp --gen-object-api --force-empty --gen-mutable
          -o "${GEN_DIR}/api" "${LIBEDGETPU_DIR}/api/driver_options.fbs"
  DEPENDS "${LIBEDGETPU_DIR}/api/driver_options.fbs")
add_custom_command(
  OUTPUT "${GEN_DIR}/driver/usb/usb_latest_firmware.h"
  COMMAND "${RUN}" python3 "${CMAKE_CURRENT_LIST_DIR}/cmake/gen_firmware.py"
          "${GEN_DIR}/driver/usb/usb_latest_firmware.h"
          "${LIBEDGETPU_DIR}/driver/usb/apex_latest_single_ep.bin"
          "${LIBEDGETPU_DIR}/driver/usb/apex_latest_multi_ep.bin"
  DEPENDS "${CMAKE_CURRENT_LIST_DIR}/cmake/gen_firmware.py"
          "${LIBEDGETPU_DIR}/driver/usb/apex_latest_single_ep.bin"
          "${LIBEDGETPU_DIR}/driver/usb/apex_latest_multi_ep.bin")
add_custom_target(edgetpu_generated DEPENDS ${EDGETPU_GENERATED})

set(EDGETPU_SRCS
  api/allocated_buffer.cc api/buffer.cc api/driver_options_helper.cc
  api/layer_information.cc api/tensor_util.cc api/watchdog.cc
  driver/aligned_allocator.cc driver/allocator.cc
  driver/beagle/beagle_kernel_top_level_handler.cc
  driver/beagle/beagle_pci_driver_provider.cc
  driver/beagle/beagle_pci_driver_provider_linux.cc
  driver/beagle/beagle_top_level_handler.cc
  driver/beagle/beagle_top_level_interrupt_manager.cc
  driver/beagle/beagle_usb_driver_provider.cc
  driver/device_buffer.cc driver/device_buffer_mapper.cc driver/dma_chunker.cc
  driver/dma_info.cc driver/dma_info_extractor.cc driver/driver.cc
  driver/driver_factory.cc driver/driver_factory_default.cc
  driver/executable_util.cc driver/instruction_buffers.cc
  driver/interrupt/grouped_interrupt_controller.cc
  driver/interrupt/interrupt_controller.cc
  driver/interrupt/top_level_interrupt_manager.cc
  driver/kernel/kernel_coherent_allocator.cc
  driver/kernel/kernel_event_handler.cc
  driver/kernel/kernel_interrupt_handler.cc
  driver/kernel/kernel_mmu_mapper.cc driver/kernel/kernel_registers.cc
  driver/kernel/linux/kernel_coherent_allocator_linux.cc
  driver/kernel/linux/kernel_event_handler_linux.cc
  driver/kernel/linux/kernel_event_linux.cc
  driver/kernel/linux/kernel_registers_linux.cc
  driver/memory/buddy_address_space.cc driver/memory/buddy_allocator.cc
  driver/memory/dual_address_space.cc driver/memory/mmio_address_space.cc
  driver/memory/mmu_mapper.cc driver/memory/nop_address_space.cc
  driver/mmio/coherent_allocator.cc driver/mmio_driver.cc
  driver/package_registry.cc driver/package_verifier.cc
  driver/real_time_dma_scheduler.cc driver/registers/registers.cc
  driver/request.cc driver/run_controller.cc
  driver/scalar_core_controller.cc driver/single_queue_dma_scheduler.cc
  driver/single_tpu_request.cc
  driver/usb/libusb_options_default.cc driver/usb/local_usb_device.cc
  driver/usb/usb_dfu_commands.cc driver/usb/usb_dfu_util.cc
  driver/usb/usb_driver.cc driver/usb/usb_io_request.cc
  driver/usb/usb_ml_commands.cc driver/usb/usb_registers.cc
  driver/usb/usb_standard_commands.cc
  driver_shared/time_stamper/driver_time_stamper.cc
  port/blocking_counter.cc port/default/port_from_tf/logging.cc
  port/default/port_from_tf/status.cc port/default/port_from_tf/statusor.cc
  port/default/stringprintf.cc port/shared_mutex.cc port/timer_portable.cc
  tflite/custom_op.cc tflite/custom_op_data.cc tflite/custom_op_direct.cc
  tflite/custom_op_user_data_direct.cc tflite/edgetpu_c.cc
  tflite/edgetpu_delegate_for_custom_op.cc
  tflite/edgetpu_delegate_for_custom_op_tflite_plugin.cc)
list(TRANSFORM EDGETPU_SRCS PREPEND "${LIBEDGETPU_DIR}/")
# The few LiteRT C-API helpers libedgetpu needs are compiled in directly, as
# upstream does, so the library does not depend on a TFLite shared object.
list(APPEND EDGETPU_SRCS
  "${LITERT_DIR}/tflite/c/common_internal.cc"
  "${LITERT_DIR}/tflite/core/c/common.cc"
  "${LITERT_DIR}/tflite/util.cc"
  "${LITERT_DIR}/tflite/array.cc")
set(EDGETPU_VARIANT_SRCS
  "${LIBEDGETPU_DIR}/tflite/edgetpu_context_direct.cc"
  "${LIBEDGETPU_DIR}/tflite/edgetpu_manager_direct.cc")
set(EDGETPU_INCLUDES
  "${LIBEDGETPU_DIR}" "${GEN_DIR}" "${SHIM_DIR}" "${LITERT_DIR}")

add_library(edgetpu_common OBJECT ${EDGETPU_SRCS})
add_dependencies(edgetpu_common edgetpu_generated)
target_include_directories(edgetpu_common PRIVATE ${EDGETPU_INCLUDES})
target_compile_definitions(edgetpu_common PRIVATE DARWINN_PORT_DEFAULT)
target_link_libraries(edgetpu_common PRIVATE
  flatbuffers absl::flags absl::hash absl::raw_hash_set absl::str_format
  absl::strings)

function(add_edgetpu_variant name dir)
  add_library(${name} SHARED ${EDGETPU_VARIANT_SRCS}
              $<TARGET_OBJECTS:edgetpu_common>)
  add_dependencies(${name} edgetpu_generated)
  target_include_directories(${name} PRIVATE ${EDGETPU_INCLUDES})
  target_compile_definitions(${name} PRIVATE DARWINN_PORT_DEFAULT ${ARGN})
  target_link_libraries(${name} PRIVATE
    flatbuffers absl::flags absl::hash absl::raw_hash_set absl::str_format
    absl::strings usb-1.0)
  target_link_options(${name} PRIVATE
    "-Wl,--version-script=${LIBEDGETPU_DIR}/tflite/public/libedgetpu.lds"
    "-Wl,--exclude-libs,ALL" "-Wl,--no-undefined")
  set_target_properties(${name} PROPERTIES
    OUTPUT_NAME edgetpu VERSION 1.0 SOVERSION 1
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/libedgetpu/${dir}/aarch64")
endfunction()
add_edgetpu_variant(edgetpu_std throttled THROTTLE_EDGE_TPU)
add_edgetpu_variant(edgetpu_max direct)

# --- PyCoral native extension ----------------------------------------------
# The extension receives tflite::Interpreter pointers created by the
# ai-edge-litert wheel and calls into them with its own statically linked
# copy of LiteRT, so the LiteRT version here must match the wheel's.
add_library(_pywrap_coral MODULE
  "${PYCORAL_DIR}/src/coral_wrapper.cc"
  "${LIBCORAL_DIR}/coral/error_reporter.cc"
  "${LIBCORAL_DIR}/coral/tflite_utils.cc"
  "${LIBCORAL_DIR}/coral/learn/imprinting_engine.cc"
  "${LIBCORAL_DIR}/coral/learn/utils.cc"
  "${LIBCORAL_DIR}/coral/learn/backprop/layers.cc"
  "${LIBCORAL_DIR}/coral/learn/backprop/multi_variate_normal_distribution.cc"
  "${LIBCORAL_DIR}/coral/learn/backprop/softmax_regression_model.cc"
  "${LIBCORAL_DIR}/coral/pipeline/pipelined_model_runner.cc"
  "${LIBCORAL_DIR}/coral/pipeline/internal/memory_pool_allocator.cc"
  "${LIBCORAL_DIR}/coral/pipeline/internal/segment_runner.cc"
  "${LIBCORAL_DIR}/coral/pose_estimation/posenet_decoder.cc"
  "${LIBCORAL_DIR}/coral/pose_estimation/posenet_decoder_op.cc"
  # Not part of the tensorflow-lite CMake target, but used by libcoral.
  "${LITERT_DIR}/tflite/converter/schema/schema_conversion_utils.cc")
target_include_directories(_pywrap_coral PRIVATE
  "${LIBCORAL_DIR}" "${LIBEDGETPU_DIR}" "${SHIM_DIR}" "${LITERT_DIR}")
# SYSTEM (-isystem): these exist only in the image, and -MMD leaves system headers out of the
# dependency files that the host's Ninja reads.
target_include_directories(_pywrap_coral SYSTEM PRIVATE
  "${PYTHON_INCLUDE_DIR}" "${NUMPY_INCLUDE_DIR}")
target_compile_options(_pywrap_coral PRIVATE -fvisibility=hidden)
target_link_libraries(_pywrap_coral PRIVATE
  tensorflow-lite glog::glog edgetpu_std
  absl::status absl::statusor absl::synchronization absl::strings
  absl::str_format absl::flat_hash_map absl::node_hash_map absl::span
  absl::memory)
target_link_options(_pywrap_coral PRIVATE
  "-Wl,--exclude-libs,ALL" "-Wl,--gc-sections")
set_target_properties(_pywrap_coral PROPERTIES
  PREFIX "" SUFFIX "${PYTHON_EXT_SUFFIX}"
  BUILD_WITH_INSTALL_RPATH ON INSTALL_RPATH "$ORIGIN"
  LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/pycoral")

# A Python extension links with unresolved symbols allowed, so check that nothing but
# libc/libstdc++/CPython/libedgetpu is left open.
add_custom_command(TARGET _pywrap_coral POST_BUILD
  COMMAND "${RUN}" sh -c "missing=$(aarch64-linux-gnu-nm -D --undefined-only \"$0\" | awk '{print $2}' | c++filt | grep -E '^(tflite|coral|absl|google|flatbuffers|Eigen|ruy|xnnpack)::' || true); if [ -n \"$missing\" ]; then echo \"Unresolved symbols in _pywrap_coral:\" >&2; echo \"$missing\" >&2; exit 1; fi"
          "$<TARGET_FILE:_pywrap_coral>"
  VERBATIM)

# --- LiteRT C API as a shared library -----------------------------------------
# Upstream's tflite/c/CMakeLists.txt adds LiteRT a second time, so the target is defined here
# from the same sources. Upstream has no version in the soname; installed system-wide, the
# library gets one: libtensorflowlite_c.so.2 (the C API is stable within 2.x).
add_library(tensorflowlite_c SHARED
  "${LITERT_DIR}/tflite/core/c/c_api.cc"
  "${LITERT_DIR}/tflite/core/c/c_api_create.cc"
  "${LITERT_DIR}/tflite/core/c/c_api_experimental.cc"
  "${LITERT_DIR}/tflite/core/c/common.cc"
  "${LITERT_DIR}/tflite/core/c/operator.cc")
target_link_libraries(tensorflowlite_c PRIVATE tensorflow-lite)
target_link_options(tensorflowlite_c PRIVATE
  "-Wl,--version-script,${LITERT_DIR}/tflite/c/version_script.lds")
set_target_properties(tensorflowlite_c PROPERTIES
  VERSION "${LITERT_VERSION}" SOVERSION 2
  LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/litert-c")

# --- Packages ------------------------------------------------------------------
# .deb packages and PyCoral wheels in dist/, and the board's packages unpacked in sysroot/
# (package.sh, run in the container).
set(DIST_DIR "${CMAKE_BINARY_DIR}/dist")
set(SYSROOT_DIR "${CMAKE_BINARY_DIR}/sysroot")
add_custom_command(
  OUTPUT "${SYSROOT_DIR}/.versions"
  COMMAND "${RUN}" "${CMAKE_CURRENT_LIST_DIR}/package.sh" "${CMAKE_BINARY_DIR}"
  DEPENDS edgetpu_std edgetpu_max _pywrap_coral tensorflowlite_c
          "${CMAKE_CURRENT_LIST_DIR}/package.sh" "${CMAKE_CURRENT_LIST_DIR}/cmake/make_wheel.py"
          "${CMAKE_CURRENT_LIST_DIR}/versions.env"
  COMMENT "Packaging .deb files and PyCoral wheels"
  VERBATIM)
add_custom_target(packages ALL DEPENDS "${SYSROOT_DIR}/.versions")

# --- benchmark_model (not built by default) -------------------------------------
add_custom_command(
  OUTPUT "${CMAKE_BINARY_DIR}/tools/benchmark_model"
  COMMAND "${CMAKE_COMMAND}" -E make_directory "${CMAKE_BINARY_DIR}/tools"
  COMMAND "${RUN}" aarch64-linux-gnu-strip -o "${CMAKE_BINARY_DIR}/tools/benchmark_model"
          "$<TARGET_FILE:benchmark_model>"
  DEPENDS benchmark_model
  VERBATIM)
add_custom_target(benchmark DEPENDS "${CMAKE_BINARY_DIR}/tools/benchmark_model")
