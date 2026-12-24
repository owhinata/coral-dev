# Targets and tests that use the board, over SSH with the key of mdt (scripts/):
#   deploy        copies what "install" installs to /home/mendel/work/<project>, if it changed
#   deploy-force  copies all of it
#   run           deploys, then runs the app until it ends or Ctrl-C
# The address of the board is found with mdt; -DCORAL_IP=ADDRESS or the environment variable
# CORAL_IP names another one.
set(_CORAL_BOARD_SH ${CMAKE_CURRENT_LIST_DIR}/coral-board.sh)
set(_CORAL_SCRIPTS_DIR ${CMAKE_CURRENT_LIST_DIR}/../scripts)
set(CORAL_IP "" CACHE STRING "Address of the board (empty: the environment variable, or found with mdt)")
# PyCoral is in this venv, not in the system's python3.
set(BOARD_PYTHON /home/mendel/.litert/bin/python CACHE STRING
    "Python on the board, in the venv with PyCoral")
set(CORAL_BOARD_DIR /home/mendel/work/${PROJECT_NAME})
set(_CORAL_BOARD_ENV)
if(CORAL_IP)
  set(_CORAL_BOARD_ENV ${CMAKE_COMMAND} -E env CORAL_IP=${CORAL_IP})
endif()
enable_testing()

# coral_add_board_targets(
#   [RUN "COMMAND"]           # in the app's directory; -DRUN_COMMAND=... runs another one
#   [DEPENDS TARGET...]       # what deploy builds first (default: the target named like the project)
#   [AFTER_DEPLOY "COMMAND"]) # on the board, in the app's directory, after the files are copied
# The files are those of the install() commands without COMPONENT.
function(coral_add_board_targets)
  # PARSE_ARGV keeps the semicolons of a shell command.
  cmake_parse_arguments(PARSE_ARGV 0 ARG "" "RUN;AFTER_DEPLOY" "DEPENDS")
  # The app's command is not cached: it may contain options of the app (the model of a size),
  # and a cached one would stay when they change. RUN_COMMAND is only for the user.
  set(RUN_COMMAND "" CACHE STRING "What the target run runs on the board instead of the app's command")
  set(run "${ARG_RUN}")
  if(RUN_COMMAND)
    set(run "${RUN_COMMAND}")
  endif()
  if(NOT ARG_DEPENDS AND TARGET ${PROJECT_NAME})
    set(ARG_DEPENDS ${PROJECT_NAME})
  endif()

  set(files ${PROJECT_BINARY_DIR}/board)
  foreach(target deploy deploy-force)
    set(env ${_CORAL_BOARD_ENV})
    if(target STREQUAL deploy-force)
      set(env ${CMAKE_COMMAND} -E env CORAL_DEPLOY_FORCE=1 ${_CORAL_BOARD_ENV})
    endif()
    add_custom_target(${target}
      COMMAND ${CMAKE_COMMAND} -E rm -rf ${files}
      COMMAND ${CMAKE_COMMAND} --install ${PROJECT_BINARY_DIR} --prefix ${files}
              --component Unspecified
      COMMAND ${env} ${_CORAL_BOARD_SH} deploy ${files} ${CORAL_BOARD_DIR} "${ARG_AFTER_DEPLOY}"
      DEPENDS ${ARG_DEPENDS} USES_TERMINAL VERBATIM
      COMMENT "Copying to ${CORAL_BOARD_DIR} on the board")
  endforeach()
  if(run)
    coral_add_board_run(run "${run}")
  endif()

  # The tests on the board need the current files there.
  add_test(NAME deploy COMMAND ${CMAKE_COMMAND} --build ${PROJECT_BINARY_DIR} --target deploy)
  set_tests_properties(deploy PROPERTIES FIXTURES_SETUP board LABELS board RESOURCE_LOCK board)
endfunction()

# coral_add_board_run(TARGET "COMMAND"): a target that deploys, then runs COMMAND in the app's
# directory on the board. After coral_add_board_targets.
function(coral_add_board_run target command)
  add_custom_target(${target}
    COMMAND ${_CORAL_BOARD_ENV} ${_CORAL_BOARD_SH} run ${CORAL_BOARD_DIR} "${command}"
    DEPENDS deploy USES_TERMINAL VERBATIM
    COMMENT "Running on the board: ${command}")
endfunction()

# coral_add_board_deploy(TARGET COMPONENT NAME [DEPENDS TARGET_OR_FILE...]): a target that
# copies the files of install(... COMPONENT NAME) to the app's directory on the board.
function(coral_add_board_deploy target)
  cmake_parse_arguments(ARG "" "COMPONENT" "DEPENDS" ${ARGN})
  set(files ${PROJECT_BINARY_DIR}/board-${ARG_COMPONENT})
  add_custom_target(${target}
    COMMAND ${CMAKE_COMMAND} -E rm -rf ${files}
    COMMAND ${CMAKE_COMMAND} --install ${PROJECT_BINARY_DIR} --prefix ${files}
            --component ${ARG_COMPONENT}
    COMMAND ${_CORAL_BOARD_ENV} ${_CORAL_BOARD_SH} deploy ${files} ${CORAL_BOARD_DIR}
    DEPENDS ${ARG_DEPENDS} USES_TERMINAL VERBATIM
    COMMENT "Copying ${ARG_COMPONENT} to ${CORAL_BOARD_DIR} on the board")
endfunction()

# coral_add_board_test(NAME "COMMAND" "PATTERN" [LABELS LABEL...] [TIMEOUT SECONDS]): runs
# COMMAND in the app's directory on the board; it must succeed and its output must match
# PATTERN (grep -E; "" for any output). After coral_add_board_targets.
function(coral_add_board_test name command pattern)
  cmake_parse_arguments(ARG "" "TIMEOUT" "LABELS" ${ARGN})
  # PASS_REGULAR_EXPRESSION would ignore the exit status.
  add_test(NAME ${name} COMMAND ${_CORAL_BOARD_ENV} ${_CORAL_BOARD_SH} test
           ${CORAL_BOARD_DIR} "${command}" "${pattern}")
  set_tests_properties(${name} PROPERTIES FIXTURES_REQUIRED board LABELS "board;${ARG_LABELS}"
                       RESOURCE_LOCK board)
  if(ARG_TIMEOUT)
    set_tests_properties(${name} PROPERTIES TIMEOUT ${ARG_TIMEOUT})
  endif()
endfunction()
