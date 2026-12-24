#!/usr/bin/env bash
# coral-board.sh — Copies an app to the board and runs it there, over SSH with the key of mdt
# (scripts/deploy.sh, scripts/run.sh). For the targets of coral-board.cmake.
#
# Usage: coral-board.sh deploy FROM DIR [COMMAND]
#        coral-board.sh run DIR COMMAND
#        coral-board.sh test DIR COMMAND [PATTERN]
#   CORAL_IP is the address of the board (default: found with mdt), and CORAL_DEPLOY_FORCE=1
#   copies all files, changed or not.
set -euo pipefail

SCRIPTS="$(cd "$(dirname "$0")/../scripts" && pwd)"

deploy() {  # files of the app, directory on the board, command to run there afterwards
    local from="$1" dir="$2" after="${3:-}" files=() file
    while IFS= read -r -d '' file; do
        files+=("$from/$file:$file")
    done < <(cd "$from" && find . \( -type f -o -type l \) -printf '%P\0' | sort -z)
    [ "${#files[@]}" -gt 0 ] || { echo "no files in $from" >&2; return 1; }
    # Only what has another SHA-256 than the file on the board
    CORAL_DEPLOY_DIR="$dir" "$SCRIPTS/deploy.sh" "${files[@]}"
    [ -z "$after" ] || CORAL_QUIET=1 "$SCRIPTS/run.sh" "cd '$dir' && $after"
}

run() {  # directory on the board, command
    local status=0
    # With a terminal here, run.sh gives the command one on the board too, so Ctrl-C reaches it.
    "$SCRIPTS/run.sh" "cd '$1' && $2" || status=$?
    [ "$status" != 130 ] || status=0   # ended with Ctrl-C
    return "$status"
}

run_test() {  # directory on the board, command, pattern (grep -E) that the output must have
    local output status=0
    output="$(CORAL_QUIET=1 "$SCRIPTS/run.sh" "cd '$1' && $2" 2>&1 < /dev/null)" || status=$?
    printf '%s\n' "$output"
    [ "$status" = 0 ] || { echo "exit status $status" >&2; return 1; }
    [ -z "${3:-}" ] || grep -qE -- "$3" <<< "$output" || { echo "not in the output: $3" >&2; return 1; }
}

case "${1:-}" in
    deploy | run) "$@" ;;
    test) shift; run_test "$@" ;;
    *) sed -n '2,/^set/p' "$0" | grep '^#' | cut -c3- >&2; exit 2 ;;
esac
