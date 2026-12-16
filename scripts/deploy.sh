#!/usr/bin/env bash
# deploy.sh — Deploy files to Coral Dev Board via scp.
#
# Uses mdt for device auto-detection and mdt's SSH key for authentication.
# Only files that differ from the copy on the board (SHA-256) are sent, so deploying
# again after a small change is quick.
#
# Environment variables:
#   CORAL_DEPLOY_DIR    Remote deploy directory
#   CORAL_IP            IP address (optional, auto-detected via mdt if empty)
#   CORAL_DEPLOY_FORCE  Set to 1 to send every file, changed or not (same as --force). The
#                       CMake deploy targets pass it on:
#                       CORAL_DEPLOY_FORCE=1 cmake --build build/<app> --target deploy
#
# Usage: deploy.sh [-f | --force] <local:remote> [...]
#   -f, --force  Send every file, changed or not
#   remote is relative to CORAL_DEPLOY_DIR and may contain directories.
set -euo pipefail

force=${CORAL_DEPLOY_FORCE:-0}
case "${1:-}" in
    -f | --force) force=1; shift ;;
esac

: "${CORAL_DEPLOY_DIR:?CORAL_DEPLOY_DIR is required}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

MDT_KEY="$HOME/.config/mdt/keys/mdt.key"
if [ ! -f "$MDT_KEY" ]; then
    echo "Error: mdt key not found at $MDT_KEY" >&2
    echo "  Run: mdt shell (to generate key on first connection)" >&2
    exit 1
fi

locals=()
remotes=()
for mapping in "$@"; do
    local_path="${mapping%%:*}"
    if [ ! -f "$local_path" ]; then
        echo "Error: File not found: $local_path" >&2
        exit 1
    fi
    locals+=("$local_path")
    remotes+=("${mapping#*:}")
done

IP=$("$SCRIPT_DIR/resolve-ip.sh")

SSH_OPTS=(-i "$MDT_KEY" -o StrictHostKeyChecking=no -o ConnectTimeout=5)

# One connection: create the directories, then print the SHA-256 of the files already there.
# The names come in on stdin, NUL-separated, so they need no quoting.
declare -A remote_hash=()
while read -r hash name; do
    remote_hash["$name"]=$hash
done < <(printf '%s\0' "${remotes[@]}" | ssh "${SSH_OPTS[@]}" mendel@"${IP}" \
    "mkdir -p '${CORAL_DEPLOY_DIR}' && cd '${CORAL_DEPLOY_DIR}' && names=\$(mktemp) &&
     cat > \"\$names\" &&
     xargs -0 -r -n 1 dirname < \"\$names\" | sort -u | xargs -r -d '\n' mkdir -p &&
     { xargs -0 -r sha256sum -- < \"\$names\" 2>/dev/null; rm -f \"\$names\"; }; true")

# --- SCP transfer of the files that changed ---
sent=0
for i in "${!locals[@]}"; do
    local_path="${locals[$i]}"
    remote_name="${remotes[$i]}"
    if [ "$force" != 1 ] &&
       [ "$(sha256sum < "$local_path" | cut -d' ' -f1)" = "${remote_hash[$remote_name]:-}" ]; then
        continue
    fi
    echo "  ${remote_name}"
    scp -q "${SSH_OPTS[@]}" "$local_path" "mendel@${IP}:${CORAL_DEPLOY_DIR}/${remote_name}"
    sent=$((sent + 1))
done

if [ "$sent" = "${#locals[@]}" ]; then
    echo "Deployed to ${IP}:${CORAL_DEPLOY_DIR}/ (${sent} files sent)"
else
    echo "Deployed to ${IP}:${CORAL_DEPLOY_DIR}/ (${sent} of ${#locals[@]} files sent, the rest unchanged)"
fi
