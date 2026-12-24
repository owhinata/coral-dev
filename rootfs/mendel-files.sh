#!/usr/bin/env bash
# Started by build.sh in the container of apps/coral.sh. Takes what Debian does not have from
# the root file system of Mendel Linux: the services that mdt uses, and the Wi-Fi firmware.
#
# Usage: mendel-files.sh FLASH_PACKAGE_ZIP DIRECTORY    # the files go below DIRECTORY
set -euo pipefail

zip=$1 out=$2
tmp="$(mktemp -d -p "$out/..")"
trap 'rm -rf "$tmp"' EXIT

# An Android sparse image of an ext4 file system
unzip -q -j "$zip" '*/rootfs_arm64.img' -d "$tmp"
simg2img "$tmp/rootfs_arm64.img" "$tmp/rootfs.img"
rm "$tmp/rootfs_arm64.img"

# copy MODE FROM [TO]: one file of the image; TO is given when Debian needs another name
copy() {
    local to="$out${3:-$2}"
    mkdir -p "$(dirname "$to")"
    debugfs -R "dump $2 $to" "$tmp/rootfs.img" 2> /dev/null
    [ -s "$to" ] || { echo "not in $zip: $2" >&2; exit 1; }
    chmod "$1" "$to"
}

# mdt: the USB network and serial port (usb-gadget), and the service that takes the key of a
# computer over USB when no key is there (mdt-keymaster)
copy 755 /usr/bin/mdt-keymaster
copy 755 /usr/bin/usb-gadget-start.sh
copy 755 /usr/bin/usb-gadget-stop.sh
for unit in mdt-keymaster.path mdt-keymaster.service usb-gadget.service usb-gadget-getty-ttyGS0.service; do
    copy 644 /lib/systemd/system/$unit /usr/lib/systemd/system/$unit
done
copy 644 /etc/dnsmasq.d/02-usb-gadget
copy 644 /etc/dnsmasq.d/99-no-default-dns
copy 644 /etc/dnsmasq.d/99-no-default-route
copy 644 /etc/avahi/services/mdt.service

# Wi-Fi (QCA6174). The mainline driver ath10k reads the calibration data from board.bin; the
# data of this board is the file bdwlan30.bin of the driver that Mendel Linux used.
wifi=ath10k/QCA6174/hw3.0
copy 644 /lib/firmware/$wifi/firmware-4.bin /usr/lib/firmware/$wifi/firmware-4.bin
copy 644 /lib/firmware/$wifi/firmware-6.bin /usr/lib/firmware/$wifi/firmware-6.bin
copy 644 /lib/firmware/$wifi/board-2.bin /usr/lib/firmware/$wifi/board-2.bin
copy 644 /lib/firmware/bdwlan30.bin /usr/lib/firmware/$wifi/board.bin
