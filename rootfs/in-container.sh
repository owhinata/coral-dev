#!/usr/bin/env bash
# Started by build.sh in its container. Arguments: owner of the result, libedgetpu variant.
set -euo pipefail

ssh-keygen -l -f /out/authorized_keys > /dev/null ||
    { echo 'not a public key: the key that build.sh was given' >&2; exit 1; }

mkdir /binfmt && mount -t binfmt_misc none /binfmt
# The start of an ELF file for arm64 and the bits to compare
magic='\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\xb7\x00'
mask='\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff'
printf '%s' ":arm64:M::$magic:$mask:/usr/bin/qemu-aarch64-static:OCF" > /binfmt/register

# What is done after the packages are installed. mmdebstrap sets $1 to the new root.
hooks=()
hook() { hooks+=("--customize-hook=$1"); }
VENV=/home/mendel/.litert

# shellcheck disable=SC2016  # $1 is for mmdebstrap
{
hook 'tar-in /out/add.tar /'
hook 'for m in "$1"/usr/lib/modules/*; do chroot "$1" depmod "${m##*/}"; done'
# The mainline kernel only trusts the upstream-signed regulatory database; without it
# cfg80211 cannot use the DFS channels (e.g. 5 GHz channel 100).
hook 'chroot "$1" update-alternatives --set regulatory.db /lib/firmware/regulatory.db-upstream'

# The user. render: the GPU's node /dev/dri/renderD*. apex: the Edge TPU (65-apex.rules).
hook 'chroot "$1" passwd -l root'
hook 'chroot "$1" useradd -m -u 1000 -s /bin/bash -G sudo,plugdev,netdev,video mendel'
hook 'chroot "$1" groupadd -f apex'
hook 'chroot "$1" groupadd -f -r render'
hook 'chroot "$1" usermod -aG apex,render mendel'
hook 'chroot "$1" chpasswd -e < /out/password'
hook 'install -d -m 700 "$1/home/mendel/.ssh"'
hook 'install -m 600 /out/authorized_keys "$1/home/mendel/.ssh/authorized_keys"'

# The Edge TPU runtime of edgetpu/: libedgetpu and LiteRT's C API for the system, PyCoral in
# a venv. The wheel names the version of ai-edge-litert that it needs.
hook 'mkdir "$1/tmp/dist" && cp /out/dist/* "$1/tmp/dist/"'
if [ "$2" = max ]; then
    # The package asks about the heat warning and cannot be installed unattended otherwise.
    hook 'echo libedgetpu1-max libedgetpu/accepted-eula boolean true | chroot "$1" debconf-set-selections'
fi
hook 'chroot "$1" sh -c "dpkg -i /tmp/dist/*.deb"'
hook "chroot \"\$1\" python3 -m venv $VENV"
hook "chroot \"\$1\" sh -c '$VENV/bin/pip install --no-cache-dir /tmp/dist/*.whl Pillow opencv-python-headless'"
hook "chroot \"\$1\" $VENV/bin/python -c 'import numpy, PIL.Image, cv2, ai_edge_litert, pycoral.utils.edgetpu'"
hook "chroot \"\$1\" $VENV/bin/pip list --format=freeze > /out/python-packages.txt"
hook 'rm -r "$1/tmp/dist"'
hook 'chroot "$1" chown -R mendel:mendel /home/mendel'

# mdt-keymaster, usb-gadget*: Mendel's services for mdt. weston: rootfs/files.
hook 'chroot "$1" systemctl enable NetworkManager ssh avahi-daemon dnsmasq mdt-keymaster usb-gadget usb-gadget-getty-ttyGS0 serial-getty@ttymxc0.service systemd-timesyncd seatd weston'
# Each board makes its own host keys and machine ID. resolv.conf is the one of this container,
# which the hooks above needed; NetworkManager writes the board's.
hook 'rm -f "$1"/etc/ssh/ssh_host_* "$1/etc/resolv.conf"'
hook ': > "$1/etc/machine-id"'
hook 'chroot "$1" dpkg-query -W > /out/packages.txt'
}

# The same sources as in Debian's container image, which the board had until now
mmdebstrap --architectures=arm64 --variant=apt --mode=root \
    --include="$(sed 's/#.*//' /in/packages | xargs | tr ' ' ,)" \
    "${hooks[@]}" \
    trixie /out/rootfs.tar \
    'deb http://deb.debian.org/debian trixie main' \
    'deb http://deb.debian.org/debian trixie-updates main' \
    'deb http://deb.debian.org/debian-security trixie-security main'
chown "$1" /out/rootfs.tar /out/packages.txt /out/python-packages.txt
chmod 600 /out/rootfs.tar
