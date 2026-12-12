#!/bin/bash
# Run on the original Mendel board, booted with the patched mainline kernel.
set -euo pipefail
[[ $# == 3 && $(id -u) == 0 ]] || { echo 'Usage: sudo prepare-rootfs.sh DEBIAN_BASE_TAR NEW_ROOTFS_DIR EDGETPU_DIST_DIR' >&2; exit 2; }
base=$(realpath "$1")
root=$2
# Output of edgetpu/build.sh (edgetpu/out/dist): libedgetpu .debs + PyCoral wheel.
dist=$(realpath "$3")
shopt -s nullglob
edgetpu_debs=("$dist"/libedgetpu1-std_*_arm64.deb "$dist"/libedgetpu-dev_*_arm64.deb)
pycoral_wheels=("$dist"/pycoral-*-cp313-cp313-linux_aarch64.whl)
shopt -u nullglob
[[ ${#edgetpu_debs[@]} == 2 && ${#pycoral_wheels[@]} == 1 ]] || { echo "Missing libedgetpu .debs or PyCoral wheel in $dist" >&2; exit 1; }
[[ $(uname -m) == aarch64 && ! -e $root ]] || { echo 'Requires arm64 and a new rootfs directory' >&2; exit 1; }
[[ $(id -u mendel) == 1000 && $(id -g mendel) == 1000 ]]
for file in /home/mendel/.ssh/authorized_keys /lib/firmware/bdwlan30.bin /usr/bin/mdt-keymaster /usr/bin/usb-gadget-start.sh; do
  [[ -e $file ]] || { echo "Missing Mendel dependency: $file" >&2; exit 1; }
done
mkdir -p "$root"
root=$(realpath "$root")
cleanup() {
  for path in "$root/dev/pts" "$root/dev" "$root/sys" "$root/proc"; do
    if mountpoint -q "$path"; then umount "$path" || true; fi
  done
}
trap cleanup EXIT
tar --numeric-owner -xf "$base" -C "$root"
cp -L /etc/resolv.conf "$root/etc/resolv.conf"
mkdir -p "$root"/{proc,sys,dev/pts}
mount -t proc proc "$root/proc"
mount --bind /sys "$root/sys"
mount --bind /dev "$root/dev"
mount --bind /dev/pts "$root/dev/pts"
chroot "$root" apt-get update
chroot "$root" env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  systemd-sysv systemd-timesyncd udev e2fsprogs openssh-server network-manager wpasupplicant \
  avahi-daemon dnsmasq python3 python3-venv python3-requests python3-netifaces sudo kmod iproute2 ca-certificates rsync \
  libusb-1.0-0 git vim less patch
chroot "$root" useradd -m -u 1000 -s /bin/bash -G sudo,plugdev,netdev mendel
chroot "$root" usermod -p "$(getent shadow mendel | cut -d: -f2)" mendel
chroot "$root" groupadd -f apex
chroot "$root" usermod -aG apex mendel
install -d -m 700 -o 1000 -g 1000 "$root/home/mendel/.ssh"
install -m 600 -o 1000 -g 1000 /home/mendel/.ssh/authorized_keys "$root/home/mendel/.ssh/authorized_keys"
shopt -s nullglob
profiles=(/etc/NetworkManager/system-connections/*.nmconnection)
(( ${#profiles[@]} > 0 )) || { echo 'No NetworkManager profiles found' >&2; exit 1; }
install -m 600 "${profiles[@]}" "$root/etc/NetworkManager/system-connections/"
install -d "$root/lib/firmware/ath10k/QCA6174/hw3.0" "$root/lib/modules"
cp -a /lib/firmware/ath10k/QCA6174/hw3.0/. "$root/lib/firmware/ath10k/QCA6174/hw3.0/"
cp -a "/lib/modules/$(uname -r)" "$root/lib/modules/"
install -m 644 /etc/avahi/services/mdt.service "$root/etc/avahi/services/mdt.service"
install -m 755 /usr/bin/mdt-keymaster /usr/bin/usb-gadget-start.sh /usr/bin/usb-gadget-stop.sh "$root/usr/bin/"
install -m 644 /lib/systemd/system/{mdt-keymaster.path,mdt-keymaster.service,usb-gadget.service,usb-gadget-getty-ttyGS0.service} "$root/lib/systemd/system/"
install -m 644 /etc/dnsmasq.d/{02-usb-gadget,99-no-default-dns,99-no-default-route} "$root/etc/dnsmasq.d/"
printf '%s\n' 'SUBSYSTEM=="apex", MODE="0660", GROUP="apex"' > "$root/etc/udev/rules.d/65-apex.rules"
printf '%s\n' 'purple-horse-debian' > "$root/etc/hostname"
printf '%s\n' '127.0.0.1 localhost' '127.0.1.1 purple-horse-debian' > "$root/etc/hosts"
# Edge TPU runtime (libedgetpu built against LiteRT) and PyCoral for the system
# Python 3.13; see edgetpu/ and docs/*/technical/litert_pycoral.md.
install -d "$root/tmp/edgetpu-dist"
install -m 644 "${edgetpu_debs[@]}" "${pycoral_wheels[@]}" "$root/tmp/edgetpu-dist/"
chroot "$root" /bin/bash -c 'dpkg -i /tmp/edgetpu-dist/*.deb'
venv=/home/mendel/.venvs/litert
chroot "$root" /usr/bin/python3 -m venv "$venv"
# The wheel pins the matching ai-edge-litert version.
chroot "$root" /bin/bash -c "$venv/bin/python -m pip install --no-cache-dir /tmp/edgetpu-dist/pycoral-*.whl Pillow opencv-python-headless && $venv/bin/python -c 'import numpy, PIL.Image, cv2, ai_edge_litert, pycoral.utils.edgetpu; print(\"PyCoral imports OK\")'"
rm -r "$root/tmp/edgetpu-dist"
chown -R 1000:1000 "$root$venv"
chroot "$root" systemctl enable NetworkManager ssh avahi-daemon dnsmasq mdt-keymaster usb-gadget usb-gadget-getty-ttyGS0 serial-getty@ttymxc0.service systemd-timesyncd
rm -f "$root/.dockerenv" "$root/usr/sbin/policy-rc.d"
: > "$root/etc/machine-id"
echo "Rootfs prepared: $root"
