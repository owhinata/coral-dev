#!/bin/bash
# test-restore-home.sh — Tests how restore-home.sh compares the SSH keys of the eMMC and of
# the SD card. Runs on the PC, without the board; needs ssh-keygen.
#
# Usage: kernel/debian13/test-restore-home.sh
set -euo pipefail

dir="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"

ssh-keygen -q -t ed25519 -N '' -C one -f k1
ssh-keygen -q -t ed25519 -N '' -C two -f k2
key1="$(cat k1.pub)" key2="$(cat k2.pub)"
printf '%s\n' "$key1" > lf
printf '%s\r\n\r\n' "$key1" > crlf                    # as mdt writes it
printf '# a comment\n\n%s\n' "$key1" > commented
printf '%s\n' "$key2" > other
printf '%s\n%s\n' "$key1" "$key2" > both
printf '%s\n%s\n' "$key2" "$key1" > both-reversed
printf 'command="true" %s\n' "$key1" > option
printf '%s\ninvalid\n' "$key1" > key-and-junk
: > empty
printf '\r\n\n' > blank
printf '# comment only\n' > comment-only
printf 'invalid\n' > invalid

failed=0
# expect STATUS EMMC_FILE SD_FILE
expect() {
  local status=0
  bash "$dir/restore-home.sh" --check-keys "$2" "$3" 2> /dev/null || status=1
  if [[ $status == "$1" ]]; then
    echo "ok    $2 / $3"
  else
    echo "FAIL  $2 / $3: status $status, expected $1"
    failed=1
  fi
}

# The same keys
expect 0 lf lf
expect 0 lf crlf
expect 0 crlf lf
expect 0 lf commented
expect 0 both both-reversed
expect 0 option option
expect 0 key-and-junk key-and-junk
# Other keys, or other options of the same key
expect 1 lf other
expect 1 lf both
expect 1 lf option
expect 1 lf key-and-junk
# No valid key on one side or on both
expect 1 lf empty
expect 1 empty lf
expect 1 empty empty
expect 1 blank blank
expect 1 comment-only comment-only
expect 1 invalid invalid
expect 1 lf missing
expect 1 missing lf
expect 1 missing missing
exit "$failed"
