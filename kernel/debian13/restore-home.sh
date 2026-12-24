#!/bin/bash
set -euo pipefail

# keys FILE: the key lines of an authorized_keys file, sorted: with their options, without CR,
# comments and empty lines. Fails when the file cannot be read or when ssh-keygen finds no
# valid public key in it.
keys() {
  ssh-keygen -l -f "$1" > /dev/null 2>&1 || return 1
  tr -d '\r' < "$1" | grep -vE '^[[:space:]]*(#|$)' | sort
}

# same_keys EMMC_FILE SD_FILE: fails unless both files have a valid key and the same key lines.
# mdt writes its key with CR LF and rootfs/build.sh with LF, so line ends are not compared.
same_keys() {
  local emmc sd
  emmc="$(keys "$1")" || { echo "No valid SSH key on the eMMC: $1" >&2; return 1; }
  sd="$(keys "$2")" || { echo "No valid SSH key on the SD card: $2" >&2; return 1; }
  [[ $emmc == "$sd" ]] || { echo 'The SSH keys of the eMMC and of the SD card differ' >&2; return 1; }
}

# Only the comparison, for test-restore-home.sh
if [[ ${1:-} == --check-keys && $# == 3 ]]; then
  same_keys "$2" "$3"
  exit
fi
[[ ${1:-} == --mount-home && $# == 1 ]] || { echo 'Usage: sudo restore-home.sh --mount-home' >&2; exit 2; }
test "$(id -u)" = 0
test "$(findmnt -n -o SOURCE /)" = /dev/mmcblk0p2
test "$(blkid -s UUID -o value /dev/mmcblk1p1)" = 395738a2-5c37-4441-aa21-78126cbb9a0c
if findmnt -rn -S /dev/mmcblk1p1; then echo 'SD card is already mounted' >&2; exit 1; fi
mkdir -p /mnt/home-inspect
if mountpoint -q /mnt/home-inspect || findmnt -rn -M /home || grep -Eq '^[[:space:]]*[^#[:space:]]+[[:space:]]+/home[[:space:]]' /etc/fstab; then
  echo 'A home mount or fstab entry already exists' >&2; exit 1
fi
mount /dev/mmcblk1p1 /mnt/home-inspect
cleanup() { if mountpoint -q /mnt/home-inspect; then umount /mnt/home-inspect || true; fi; }
trap cleanup EXIT
test "$(stat -c '%u:%g' /mnt/home-inspect/mendel)" = 1000:1000
same_keys /home/mendel/.ssh/authorized_keys /mnt/home-inspect/mendel/.ssh/authorized_keys
if [[ -e /mnt/home-inspect/mendel/.litert ]]; then
  echo 'Preserving the existing SD-card PyCoral venv without merging it.'
  rsync -aHAX --numeric-ids --ignore-existing --exclude='/mendel/.litert/***' /home/ /mnt/home-inspect/
else
  rsync -aHAX --numeric-ids --ignore-existing /home/ /mnt/home-inspect/
fi
sync
umount /mnt/home-inspect
cp -a /etc/fstab /etc/fstab.before-home-sd
printf '%s\n' 'UUID=395738a2-5c37-4441-aa21-78126cbb9a0c /home ext4 defaults,noatime,nosuid,nodev 0 2' >> /etc/fstab
systemctl daemon-reload
mount /home
findmnt -n -o SOURCE,TARGET,FSTYPE /home
