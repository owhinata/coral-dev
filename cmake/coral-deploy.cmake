# cmake/coral-deploy.cmake — shared Coral Dev Board deploy/run infrastructure
#
# Uses mdt for device auto-detection and mdt's SSH key (~/.config/mdt/keys/mdt.key)
# for scp/ssh authentication.

set(CORAL_IP "" CACHE STRING "Coral Dev Board IP address (empty = auto-detect via mdt)")

set(_CORAL_SCRIPTS_DIR "${CMAKE_CURRENT_LIST_DIR}/../scripts")

# --- coral_add_deploy_target() ---
# Arguments: DEPLOY_DIR, DEPENDS, FILES (local:remote ...)
# deploy sends only the files that differ from the board's copy; deploy-force sends them all.
function(coral_add_deploy_target)
    cmake_parse_arguments(ARG "" "DEPLOY_DIR" "DEPENDS;FILES" ${ARGN})
    foreach(target deploy deploy-force)
        set(force)
        if(target STREQUAL "deploy-force")
            set(force --force)
        endif()
        add_custom_target(${target}
            COMMAND ${CMAKE_COMMAND} -E env
                    "CORAL_IP=${CORAL_IP}"
                    "CORAL_DEPLOY_DIR=${ARG_DEPLOY_DIR}"
                    ${_CORAL_SCRIPTS_DIR}/deploy.sh ${force}
                    ${ARG_FILES}
            DEPENDS ${ARG_DEPENDS}
            USES_TERMINAL
            COMMENT "Deploying to Coral Dev Board (${ARG_DEPLOY_DIR})"
        )
    endforeach()
endfunction()

# --- coral_add_run_target() ---
# Arguments: COMMAND (command string to execute on Coral)
# Deploys first when the project has a deploy target (only changed files are sent).
function(coral_add_run_target)
    cmake_parse_arguments(ARG "" "COMMAND" "" ${ARGN})
    add_custom_target(run
        COMMAND ${CMAKE_COMMAND} -E env
                "CORAL_IP=${CORAL_IP}"
                ${_CORAL_SCRIPTS_DIR}/run.sh
                "${ARG_COMMAND}"
        USES_TERMINAL
        COMMENT "Running on Coral Dev Board"
    )
    if(TARGET deploy)
        add_dependencies(run deploy)
    endif()
endfunction()
