# rootfs/ — Debian 13 root file system and the build container

`rootfs/build.sh` makes the root file system of the Coral Dev Board on the PC, with
mmdebstrap in a container. The same image (`coral-rootfs-builder`, `Dockerfile`) is the
container of the command `coral` (`apps/coral.sh`), in which the apps and `edgetpu/` are built.

```bash
kernel/build.sh install    # once: the kernel's modules, in kernel/out/modules-staging
rootfs/build.sh            # asks for the password of the user mendel
                           # result: build/rootfs/rootfs.tar, packages.txt, python-packages.txt
```

`rootfs/build.sh max --accept-max-warning` installs the max variant of libedgetpu (see
`edgetpu/install-board.sh` for the heat warning). `MENDEL_PASSWORD_HASH` gives the password as a
hash instead of the question, and `SSH_KEY` names a file with the one public key to register
instead of the one of mdt.

| File | Contents |
|---|---|
| `Dockerfile` | The image: mmdebstrap and QEMU, the arm64 cross compiler, CMake, Ninja, mdt |
| `build.sh` | Collects what does not come from Debian and starts the container |
| `in-container.sh` | Runs mmdebstrap; the steps after the packages are its hooks |
| `mendel-files.sh` | Takes mdt's services and the Wi-Fi firmware from the flash package of Mendel Linux |
| `packages` | The Debian packages |
| `files/` | Files copied into the root file system as they are |
| `dl/` | The flash package of Mendel Linux, downloaded by `build.sh` (586 MB, not in git) |

What the root file system gets:

- the packages of `packages` from Debian 13 (trixie, with its updates and security updates)
- the kernel's modules, and from Mendel Linux the services of mdt (`mdt-keymaster`, `usb-gadget`)
  and the Wi-Fi firmware
- libedgetpu and LiteRT's C API as `.deb`, and the venv `/home/mendel/.litert` with PyCoral
  (built by `edgetpu/`)
- the user `mendel` with the password that was asked for and the public key of mdt

It has no Wi-Fi connection: connect with `nmcli` after the first start. The SSH host keys are
made at the first start. `build/rootfs/rootfs.tar` holds the hash of the password, so only its
owner can read it.

The PC needs Docker and Linux 6.7 or later (the arm64 programs of the packages run in QEMU,
registered in a user namespace of the container). Writing the result to an SD card and to the
eMMC is described in `docs/ja/technical/debian13_migration.md` /
`docs/en/technical/debian13_migration.md`.
