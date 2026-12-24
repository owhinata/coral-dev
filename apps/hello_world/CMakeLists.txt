cmake_minimum_required(VERSION 3.16)
project(hello_world C)

add_executable(hello_world src/main.c)

# What the target deploy copies to the board
install(TARGETS hello_world DESTINATION .)

include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets(RUN "./hello_world")

# On the computer, in QEMU
add_test(NAME hello COMMAND hello_world)
set_tests_properties(hello PROPERTIES PASS_REGULAR_EXPRESSION "Hello")
coral_add_board_test(hello-board "./hello_world" "Hello")
