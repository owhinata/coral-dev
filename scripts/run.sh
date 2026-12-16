#!/usr/bin/env bash
# run.sh — Execute a command on Coral Dev Board via ssh.
#
# Uses mdt for device auto-detection and mdt's SSH key for authentication.
#
# Environment variables:
#   CORAL_IP  IP address (optional, auto-detected via mdt if empty)
#   CORAL_QUIET  Set to 1 to suppress the status line (e.g. for binary output)
#
# Usage: run.sh <command>
set -euo pipefail

CMD="$1"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

MDT_KEY="$HOME/.config/mdt/keys/mdt.key"
if [ ! -f "$MDT_KEY" ]; then
    echo "Error: mdt key not found at $MDT_KEY" >&2
    echo "  Run: mdt shell (to generate key on first connection)" >&2
    exit 1
fi

IP=$("$SCRIPT_DIR/resolve-ip.sh")

SSH_OPTS=(-i "$MDT_KEY" -o StrictHostKeyChecking=no -o ConnectTimeout=5)

if [ "${CORAL_QUIET:-0}" != 1 ]; then
    echo "Running on Coral Dev Board (${IP}): ${CMD}"
fi
# From a terminal, give the command a terminal on the board too (-t): Ctrl-C then reaches the
# command there. Without one, Ctrl-C only ends ssh here, and the command keeps running on the
# board. Not when the output goes to a pipe or a file (ctest, binary output): a terminal would
# turn line ends into CRLF and mix stderr into stdout.
if [ -t 0 ] && [ -t 1 ]; then
    SSH_OPTS+=(-t)
fi
ssh "${SSH_OPTS[@]}" "mendel@${IP}" "${CMD}"
