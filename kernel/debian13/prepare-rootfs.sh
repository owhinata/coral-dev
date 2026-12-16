#!/bin/bash
# Run on the original Mendel board, booted with the patched mainline kernel.
set -euo pipefail
[[ $# -ge 3 && $# -le 5 && $(id -u) == 0 ]] || { echo 'Usage: sudo prepare-rootfs.sh DEBIAN_BASE_TAR NEW_ROOTFS_DIR EDGETPU_DIST_DIR [std | max --accept-max-warning]' >&2; exit 2; }
base=$(realpath "$1")
root=$2
# Output of the edgetpu project (build/edgetpu/dist): libedgetpu .debs + PyCoral wheel.
dist=$(realpath "$3")
# libedgetpu variant: std throttles a USB Accelerator, max runs it at full clock.
variant=${4:-std}
[[ $variant == std || $variant == max ]] || { echo 'The libedgetpu variant must be std or max' >&2; exit 2; }
# max makes a USB Accelerator run hot; edgetpu/install-board.sh --variant max prints the warning.
[[ ($variant == std && $# -le 4) || ($variant == max && ${5:-} == --accept-max-warning) ]] || { echo 'Give --accept-max-warning as the fifth argument with max, and only with max (the heat warning is printed by edgetpu/install-board.sh --variant max)' >&2; exit 2; }
shopt -s nullglob
edgetpu_debs=("$dist"/libedgetpu1-"$variant"_*_arm64.deb "$dist"/libedgetpu-dev_*_arm64.deb)
pycoral_wheels=("$dist"/pycoral-*."$variant"-cp313-cp313-linux_aarch64.whl)
shopt -u nullglob
[[ ${#edgetpu_debs[@]} == 2 && ${#pycoral_wheels[@]} == 1 ]] || { echo "Missing libedgetpu .debs or PyCoral wheel ($variant) in $dist" >&2; exit 1; }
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
  systemd-sysv systemd-timesyncd udev e2fsprogs openssh-server network-manager wpasupplicant wireless-regdb \
  avahi-daemon dnsmasq python3 python3-venv python3-requests python3-netifaces sudo kmod iproute2 ca-certificates rsync \
  libusb-1.0-0 git vim less patch v4l-utils \
  libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube weston seatd \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-gl \
  gstreamer1.0-python3-plugin-loader libpython3.13-dev \
  python3-gst-1.0 python3-gi python3-gi-cairo python3-cairo python3-opengl python3-pil python3-numpy \
  gir1.2-gtk-3.0 gir1.2-gst-plugins-base-1.0 gir1.2-gst-plugins-bad-1.0 gir1.2-rsvg-2.0
# The mainline kernel only trusts the upstream-signed regulatory database; without it
# cfg80211 cannot use the DFS channels (e.g. 5 GHz channel 100).
chroot "$root" update-alternatives --set regulatory.db /lib/firmware/regulatory.db-upstream
chroot "$root" useradd -m -u 1000 -s /bin/bash -G sudo,plugdev,netdev,video mendel
chroot "$root" usermod -p "$(getent shadow mendel | cut -d: -f2)" mendel
chroot "$root" groupadd -f apex
# GPU render node (/dev/dri/renderD*) is owned by the render group
chroot "$root" groupadd -f -r render
chroot "$root" usermod -aG render mendel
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
if [[ $variant == max ]]; then
  # The package asks the same question and cannot be installed unattended otherwise.
  chroot "$root" /bin/bash -c 'echo libedgetpu1-max libedgetpu/accepted-eula boolean true | debconf-set-selections'
fi
chroot "$root" /bin/bash -c 'dpkg -i /tmp/edgetpu-dist/*.deb'
venv=/home/mendel/.litert
chroot "$root" /usr/bin/python3 -m venv "$venv"
# The wheel pins the matching ai-edge-litert version.
chroot "$root" /bin/bash -c "$venv/bin/python -m pip install --no-cache-dir /tmp/edgetpu-dist/pycoral-*.whl Pillow opencv-python-headless && $venv/bin/python -c 'import numpy, PIL.Image, cv2, ai_edge_litert, pycoral.utils.edgetpu; print(\"PyCoral imports OK\")'"
rm -r "$root/tmp/edgetpu-dist"
chown -R 1000:1000 "$root$venv"
# Weston on the HDMI output, started at boot as mendel (seatd hands out the
# display and input devices; mendel reaches it through the video group)
cat > "$root/etc/systemd/system/weston.service" <<'WESTON_UNIT'
[Unit]
Description=Weston Wayland compositor on the HDMI output
After=seatd.service systemd-user-sessions.service
Wants=seatd.service
# The display driver is a module; keep retrying until its card shows up.
StartLimitIntervalSec=0

[Service]
User=mendel
Environment=LIBSEAT_BACKEND=seatd XDG_RUNTIME_DIR=/run/weston
RuntimeDirectory=weston
RuntimeDirectoryMode=0700
# The DRM card number of the display controller is not fixed (the GPU is a
# separate card), so look it up by its platform path.
ExecStart=/bin/sh -c 'exec weston --backend=drm --drm-device="$(basename "$(readlink -f /dev/dri/by-path/platform-32e00000.display-controller-card)")"'
Restart=on-failure
RestartSec=2

[Install]
WantedBy=graphical.target
WESTON_UNIT
install -d "$root/etc/xdg/weston"
cat > "$root/etc/xdg/weston/weston.ini" <<'WESTON_INI'
[core]
# Keep running when no monitor is connected and enable the output on hotplug.
require-outputs=none
# Never blank the screen. After the default 300 s without input Weston turns
# the output off, and a monitor without a signal then toggles hot-plug every
# few seconds, so nothing is shown until a key or the mouse is used.
idle-time=0
WESTON_INI
cat > "$root/etc/profile.d/weston.sh" <<'WESTON_PROFILE'
# Let shells of the user that runs weston.service reach the compositor.
if [ -S /run/weston/wayland-1 ] && [ -O /run/weston ]; then
  : "${XDG_RUNTIME_DIR:=/run/weston}"
  : "${WAYLAND_DISPLAY:=/run/weston/wayland-1}"
  export XDG_RUNTIME_DIR WAYLAND_DISPLAY
fi
WESTON_PROFILE
chroot "$root" systemctl enable NetworkManager ssh avahi-daemon dnsmasq mdt-keymaster usb-gadget usb-gadget-getty-ttyGS0 serial-getty@ttymxc0.service systemd-timesyncd seatd weston
rm -f "$root/.dockerenv" "$root/usr/sbin/policy-rc.d"
: > "$root/etc/machine-id"
echo "Rootfs prepared: $root"
