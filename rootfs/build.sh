#!/usr/bin/env bash
# build.sh — Make the Debian 13 root file system of the Coral Dev Board.
#
# Usage: rootfs/build.sh [std | max --accept-max-warning]    # result: build/rootfs/rootfs.tar
#   std, max   The libedgetpu variant (default: std). max runs a USB Accelerator at the full
#              clock; edgetpu/install-board.sh --variant max prints the heat warning that
#              --accept-max-warning confirms. The Edge TPU of the board is the same with both.
#   Needs the kernel's modules (kernel/build.sh install) and the key of mdt on this computer.
#   Asks for the password that the user mendel gets: sudo and the serial console ask for it.
#   The result holds the hash of the password, so only its owner can read it.
#
# Environment variables:
#   MENDEL_PASSWORD_HASH  The password as a hash, e.g. from "openssl passwd -6"; nothing is asked
#   SSH_KEY               A file with the one public key that may log in as mendel (default:
#                         the public key of mdt's key, ~/.config/mdt/keys/mdt.key)
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
TOP="$(dirname "$DIR")"
OUT="$TOP/build/rootfs"
MODULES="$TOP/kernel/out/modules-staging/lib/modules"
DIST="$TOP/build/edgetpu/dist"
# Flash package of Mendel Linux, downloaded once (586 MB)
MENDEL=enterprise-eagle-20211117215217.zip
MENDEL_URL=https://dl.google.com/coral/mendel/enterprise/$MENDEL
MENDEL_SHA256=a74f29129877ed196f1f81346e7d85b966e51e7954f244e240bd244832c81c9a
MDT_KEY="$HOME/.config/mdt/keys/mdt.key"
IMG=coral-rootfs-builder

usage() { sed -n '2,/^set/p' "$0" | grep '^#' >&2; exit 1; }
variant="${1:-std}"
case "$variant:$#:${2:-}" in
    std:[01]:|max:2:--accept-max-warning) ;;
    *) usage ;;
esac
[ -d "$MODULES" ] || { echo "missing: $MODULES (kernel/build.sh install)" >&2; exit 1; }
if [ -z "${SSH_KEY:-}" ] && [ ! -e "$MDT_KEY" ]; then
    echo "missing: $MDT_KEY (mdt makes it: mdt genkey), and no SSH_KEY" >&2
    exit 1
fi
# The file is read here, where a relative path still means what the caller meant. Only its
# one public key gets into the image, not what else a file could hold (a private key, more
# keys); in-container.sh lets ssh-keygen judge the key.
ssh_key=
if [ -n "${SSH_KEY:-}" ]; then
    ssh_key="$(tr -d '\r' < "$SSH_KEY" | grep -vE '^[[:space:]]*(#|$)')" || true
    if [ "$(grep -c . <<< "$ssh_key")" != 1 ] ||
       ! grep -qE '^(ssh|ecdsa|sk)-[a-z0-9@.-]+ [A-Za-z0-9+/]+=*( .*)?$' <<< "$ssh_key"; then
        echo "SSH_KEY must be a file with one public key: $SSH_KEY" >&2
        exit 1
    fi
fi
cd "$TOP"

# The password is asked first; the rest takes its time without questions.
if [ -z "${MENDEL_PASSWORD_HASH:-}" ]; then
    read -r -s -p 'Password for the user mendel of the new root file system: ' password < /dev/tty
    printf '\n' > /dev/tty
    read -r -s -p 'The same password again: ' again < /dev/tty
    printf '\n' > /dev/tty
    if [ -z "$password" ] || [ "$password" != "$again" ]; then
        echo 'no password, or two different ones' >&2
        exit 1
    fi
    MENDEL_PASSWORD_HASH="$(printf '%s\n' "$password" | apps/coral.sh openssl passwd -6 -stdin)"
    unset password again
fi
case "$MENDEL_PASSWORD_HASH" in
    *[:[:space:]]*) echo 'MENDEL_PASSWORD_HASH is not a hash' >&2; exit 1 ;;
    '$'?*'$'?*) ;;
    *) echo 'MENDEL_PASSWORD_HASH is not a hash' >&2; exit 1 ;;
esac

mkdir -p "$DIR/dl"
umask 077   # for the password and the result
rm -rf "$OUT/add" "$OUT/dist" && mkdir -p "$OUT"/{add,dist}
trap 'rm -rf "$OUT/add" "$OUT/add.tar" "$OUT/dist" "$OUT/password" "$OUT/authorized_keys"' EXIT

if [ ! -e "$DIR/dl/$MENDEL" ]; then
    apps/coral.sh curl -fL -o "rootfs/dl/$MENDEL.part" "$MENDEL_URL"
    mv "$DIR/dl/$MENDEL.part" "$DIR/dl/$MENDEL"
fi
echo "$MENDEL_SHA256  $DIR/dl/$MENDEL" | sha256sum -c --quiet

# The Edge TPU runtime; built only the first time
apps/coral.sh cmake -G Ninja -S edgetpu -B build/edgetpu
apps/coral.sh cmake --build build/edgetpu
cp "$DIST"/libedgetpu1-"$variant"_*_arm64.deb "$DIST"/libedgetpu-dev_*_arm64.deb \
   "$DIST"/libtensorflowlite-c2_*_arm64.deb "$DIST"/libtensorflowlite-c-dev_*_arm64.deb \
   "$DIST"/pycoral-*."$variant"-cp313-cp313-linux_aarch64.whl "$OUT/dist/"

# Everything else that does not come from Debian
(
    umask 022
    mkdir -p "$OUT/add/usr/lib/modules"
    cp -r "$DIR/files/." "$OUT/add/"
    cp -r "$MODULES/." "$OUT/add/usr/lib/modules/"
    rm -f "$OUT"/add/usr/lib/modules/*/{build,source}   # links to the source on this computer
    apps/coral.sh bash rootfs/mendel-files.sh "rootfs/dl/$MENDEL" build/rootfs/add
    chmod -R u=rwX,go=rX "$OUT/add"
)
tar -cf "$OUT/add.tar" --owner=0 --group=0 --numeric-owner -C "$OUT/add" .

if [ -n "$ssh_key" ]; then
    printf '%s\n' "$ssh_key" > "$OUT/authorized_keys"
else
    # The form in which mdt writes its key; mdt-keymaster looks for it. ssh-opts.sh finds the
    # key and lets the programs of OpenSSH run in the container.
    # shellcheck disable=SC2016  # for the shell in the container
    key="$(apps/coral.sh bash -c '. scripts/ssh-opts.sh && ssh-keygen -y -f "$MDT_KEY"')"
    echo "$(cut -d' ' -f1-2 <<< "$key") mdt" > "$OUT/authorized_keys"
fi
printf 'mendel:%s\n' "$MENDEL_PASSWORD_HASH" > "$OUT/password"

docker build -q -t "$IMG" "$DIR"
# The packages' arm64 programs run in QEMU. Since Linux 6.7 a user namespace can have its own
# binfmt_misc, so nothing needs to be registered on this computer; Docker's default limits
# do not allow making such a namespace.
docker run --rm --cap-add SYS_ADMIN --security-opt seccomp=unconfined \
    --security-opt apparmor=unconfined --security-opt systempaths=unconfined \
    -v "$DIR:/in:ro" -v "$OUT:/out" "$IMG" \
    unshare --user --map-users=0:0:65536 --map-groups=0:0:65536 --mount --pid --fork \
    bash /in/in-container.sh "$(id -u):$(id -g)" "$variant"
ls -lh "$OUT"/rootfs.tar "$OUT"/*.txt
