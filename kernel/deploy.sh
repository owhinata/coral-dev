#!/usr/bin/env bash
# deploy.sh — Copy the mainline kernel build to the Coral Dev Board. Files are
# installed under versioned names, so the Mendel kernel files in /boot are
# left untouched:
#   /boot/Image-<ver>            kernel image
#   /boot/imx8mq-phanbell*-<ver>.dtb
#   /lib/modules/<ver>/          modules (incl. gasket/apex)
# boot.scr is left unchanged; see uboot-boot.py and install-bootscr.sh.
#
# Environment variables:
#   CORAL_IP             IP address (optional, auto-detected via mdt if empty)
#   CORAL_SUDO_PASSWORD  Board sudo password (optional, prompted if empty)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT="$SCRIPT_DIR/out"
STAGE="$OUT/modules-staging/lib/modules"

VER="$(ls "$STAGE")"
[ "$(echo "$VER" | wc -l)" -eq 1 ] || { echo "expected exactly one kernel version in $STAGE, got: $VER" >&2; exit 1; }

IMAGE="$OUT/arch/arm64/boot/Image"
DTB="$OUT/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dtb"
DTB_NOPCIE="$OUT/arch/arm64/boot/dts/freescale/imx8mq-phanbell-nopcie.dtb"
DTB_TPUONLY="$OUT/arch/arm64/boot/dts/freescale/imx8mq-phanbell-tpuonly.dtb"
TARBALL="$OUT/modules-$VER.tar.gz"

echo "Kernel version: $VER"
tar -C "$OUT/modules-staging/lib/modules" -czf "$TARBALL" "$VER"
ls -lh "$IMAGE" "$DTB" "$TARBALL"

REMOTE_DIR="/home/mendel/kernel-$VER"
CORAL_DEPLOY_DIR="$REMOTE_DIR" "$ROOT/scripts/deploy.sh" \
    "$IMAGE:Image" \
    "$DTB:imx8mq-phanbell.dtb" \
    "$DTB_NOPCIE:imx8mq-phanbell-nopcie.dtb" \
    "$DTB_TPUONLY:imx8mq-phanbell-tpuonly.dtb" \
    "$TARBALL:modules.tar.gz"

if [ -z "${CORAL_SUDO_PASSWORD:-}" ]; then
    read -r -s -p 'Board sudo password: ' CORAL_SUDO_PASSWORD < /dev/tty
    printf '\n' > /dev/tty
fi
# /boot is small: the old image is removed before the new one is written.
printf '%s\n' "$CORAL_SUDO_PASSWORD" | "$ROOT/scripts/run.sh" "sudo -S -p '' sh -c 'set -e; cd $REMOTE_DIR
install -m 644 Image /boot/Image-$VER
install -m 644 imx8mq-phanbell.dtb /boot/imx8mq-phanbell-$VER.dtb
install -m 644 imx8mq-phanbell-nopcie.dtb /boot/imx8mq-phanbell-nopcie-$VER.dtb
install -m 644 imx8mq-phanbell-tpuonly.dtb /boot/imx8mq-phanbell-tpuonly-$VER.dtb
rm -rf /lib/modules/$VER
tar -C /lib/modules --no-same-owner -xzf modules.tar.gz
depmod -a $VER
sync
cmp Image /boot/Image-$VER
ls -l /boot/Image-$VER /boot/imx8mq-phanbell*-$VER.dtb; ls /lib/modules/$VER | head; df -h /boot | tail -1'"
"$ROOT/scripts/run.sh" "rm -rf $REMOTE_DIR"
echo
echo "U-Boot one-shot boot commands (via serial console):"
echo "  ext2load mmc 0:1 0x40480000 Image-$VER"
echo "  ext2load mmc 0:1 0x48000000 imx8mq-phanbell-$VER.dtb"
echo "  setenv bootargs console=ttymxc0,115200 earlycon=ec_imx6q,0x30860000,115200 root=PARTUUID=70672ec3-5eee-49ff-b3b1-eb1fbd406bf5 rootfstype=ext4 rw rootwait net.ifnames=0"
echo "  booti 0x40480000 - 0x48000000"
