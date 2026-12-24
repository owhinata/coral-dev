#!/usr/bin/env bash
# coral.sh — The command "coral", which runs a program in the container with the compiler and
# libraries of the board's Debian 13. In bash and zsh:
#
#   source apps/coral.sh
#   coral cmake -G Ninja -S apps/hello_world -B build/hello_world
#   coral cmake --build build/hello_world
#
# It works in every directory of the repository. CMake gets the toolchain file by itself. The
# container shares the network of this computer and gets the key of mdt (~/.config/mdt), so the
# targets deploy and run reach the board like scripts/run.sh does. CORAL_IP and
# CORAL_DEPLOY_FORCE are passed on.
# Scripts can run this file instead: apps/coral.sh cmake ...

CORAL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd -P)"

coral() (
    image=coral-rootfs-builder
    if [ $# -eq 0 ]; then
        echo "usage: coral COMMAND [ARGUMENT...]    # for example: coral cmake --build build/NAME" >&2
        exit 2
    fi
    here="$(pwd -P)"
    case "$here/" in
        "$CORAL_DIR"/*) ;;
        *) echo "coral: run it in $CORAL_DIR" >&2; exit 2 ;;
    esac
    docker image inspect "$image" > /dev/null 2>&1 ||
        echo "coral: making the container image; this takes some minutes" >&2
    docker build -q -t "$image" "$CORAL_DIR/rootfs" > /dev/null || exit
    # Optional arguments are arrays: zsh does not split an unquoted ${name:+-v "$value"}.
    tty=()
    if [ -t 0 ] && [ -t 1 ]; then tty=(-t); fi
    # The key that mdt made on this computer; without it only the targets for the board fail.
    mdt=()
    if [ -d "$HOME/.config/mdt" ]; then mdt=(-v "$HOME/.config/mdt:/tmp/.config/mdt:ro"); fi
    exec docker run --rm --init -i "${tty[@]}" --network host -u "$(id -u):$(id -g)" \
        -e HOME=/tmp -e TERM -e CORAL_IP -e CORAL_DEPLOY_FORCE \
        -e CMAKE_TOOLCHAIN_FILE="$CORAL_DIR/cmake/aarch64-toolchain.cmake" \
        -v "$CORAL_DIR:$CORAL_DIR" "${mdt[@]}" -w "$here" "$image" "$@"
)

if [ -n "${BASH_VERSION:-}" ] && [ "${BASH_SOURCE[0]}" = "$0" ]; then
    coral "$@"
fi
