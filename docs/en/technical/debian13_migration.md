# Migrating the Coral Dev Board to Debian 13

This records the migration of an original i.MX 8MQ / Phanbell Coral Dev Board from Mendel Linux 5 to Debian 13. First boot a separate trial SD card, back up the eMMC to the PC, install the new root filesystem, and restore the original `/home` SD card.

!!! warning "Device-specific scripts"
    The eMMC and home scripts check the partition layout and UUIDs of the board used for this migration. They stop on other layouts. Before adapting them to another board, inspect its devices with `lsblk -f` and keep a serial console connected.

## Verified setup and limitations

| Component | Result |
|---|---|
| `/` | eMMC `mmcblk0p2`, Debian 13.7 |
| `/boot` | eMMC `mmcblk0p1`, existing U-Boot and mainline 7.3.0-imx-coral+ |
| `/home` | Original SD `mmcblk1p1`, UUID `395738a2-5c37-4441-aa21-78126cbb9a0c` |
| Wi-Fi / mdt | Wi-Fi, `mdt devices`, and `mdt exec` verified |
| Edge TPU / PyCoral | Inference as a normal user through `/dev/apex_0` verified |
| Time | `systemd-timesyncd` used because the RTC does not work |

USB gadget services started, but mdt over USB was not tested. Debian's system `python3` is version 3.13.

The Edge TPU is used through libedgetpu and PyCoral built for LiteRT. The migration script installs the `libedgetpu1-std` and `libedgetpu-dev` `.deb` packages system-wide, creates a venv in `/home/mendel/.litert`, and installs `ai-edge-litert` and PyCoral into it. See [PyCoral on LiteRT and Python 3.13](litert_pycoral.md) for the build and how it works. To use it on the board:

```bash
source ~/.litert/bin/activate
python -c 'import numpy, PIL.Image, ai_edge_litert, pycoral.utils.edgetpu'
```

!!! note "Difference from the setup at migration time"
    When this migration was performed, the board used Python 3.7 and the old PyCoral / libedgetpu copied from Mendel in `~/.venvs/pycoral`. The board was later switched to the setup above and the scripts were changed to match. The changed scripts were checked as follows.

    - `prepare-rootfs.sh` was run end to end on the migrated Debian board and completed (with only the existence check for `/lib/firmware/bdwlan30.bin`, which identifies Mendel, removed). The pre-migration eMMC backup (Mendel) contains that file and every other file the script reads.
    - In a chroot of the generated rootfs, classification and detection ran on the Edge TPU from its `~/.litert` (Scarlet Macaw 0.78516, 2nd inference 2.84 ms).
    - The rootfs was exported to the PC and passed the archive checks of `write-sd.sh`.

    - `write-sd.sh` wrote that rootfs to the trial SD card and the board booted from it. Wi-Fi, `mdt devices`, access to `/dev/apex_0` as a normal user, and Edge TPU classification and detection (Scarlet Macaw 0.78516, 2nd inference 2.95 ms) were verified.

    - With the board booted from that SD card, `install-emmc.sh` rewrote the eMMC rootfs; the board then booted from the eMMC and ran inference.
    - `restore-home.sh` merged and mounted the original `/home` SD card; after a reboot, the `/home` mount, `mdt devices`, and classification, detection, and imprinting (Top-1 98%) were verified.

    - Later, the Mendel rootfs taken from the pre-migration eMMC backup was booted from the trial SD card (only the `fstab` lines that refer to the eMMC and the U-Boot install service were disabled), and the unmodified `prepare-rootfs.sh` ran successfully on it. This was the version with `git`, `vim`, `less`, and `patch` in the apt list: the generated rootfs contains them, Edge TPU classification works in a chroot (Scarlet Macaw 0.78516, 2nd inference 2.84 ms), and the archive passes the checks in `write-sd.sh`.

    - After adding camera support (`v4l-utils`, the `video` group, the camera kernel modules), Mendel was booted from the trial SD card the same way and the unmodified `prepare-rootfs.sh` was run. That rootfs was written to the trial SD card with `write-sd.sh` and booted: `running`, Wi-Fi, `/dev/apex_0`, classification (Scarlet Macaw 0.78516, 2.9 ms), camera capture as the `mendel` user, and Edge TPU classification of camera frames (25.0 fps) were verified.

    - `install-emmc.sh` was then run from that SD card to rewrite the eMMC rootfs, and the board was booted from eMMC. `restore-home.sh` mounted the `/home` SD card; after a reboot, the `/home` mount, `running`, classification and detection (Scarlet Macaw 0.78516, tie 0.840 / person 0.805), camera capture, and Edge TPU classification of camera frames (25.0 fps) were verified.

    - After adding the Wi-Fi regulatory database (`wireless-regdb`), the camera pixel clock fix (patch `0021`), the packages for edgetpuvision, and the max variant of libedgetpu, `prepare-rootfs.sh` was run end to end as the max variant on the migrated Debian board (with only the `/lib/firmware/bdwlan30.bin` existence check removed). That rootfs was written to the trial SD card with `export-rootfs.sh` and `write-sd.sh` and booted: `running`, the Wi-Fi connection on 5 GHz channel 100 (DFS), `/dev/apex_0`, camera capture (30.0 fps, no stale rows in 120 frames), five PyCoral examples, and edgetpuvision detection (30.0 fps without a display, and a response from the streaming server) were verified.

    - `install-emmc.sh` was then run from that SD card to rewrite the eMMC rootfs, and the board was booted from eMMC. `restore-home.sh` mounted the `/home` SD card; after a reboot, the `/home` mount, `running`, the Wi-Fi connection on channel 100, camera capture, seven PyCoral examples (including transfer learning), and edgetpuvision detection (30.0 fps without a display) were verified. HDMI was plugged in afterwards (hot-plug), and the edgetpuvision on-screen display (30.0 fps for both detection and classification) and `mdt devices` were verified as well.

    `backup-emmc.sh` was not rerun.

## Prerequisites

- A serial console, a separate expendable SD card of at least 8 GB, and the original `/home` SD card.
- The original Mendel environment with the `mendel` SSH key, Wi-Fi configuration, `mdt-services`, and `usb-gadget`. The rootfs preparation script copies these files; it cannot prepare a fresh rootfs from Debian alone.
- The patched [mainline kernel](linux_mainline_port.md), version 7.3.0-imx-coral+, running on the board, with its Image and DTB in `kernel/out/`. The Wi-Fi board data and DTB are specific to the board.
- The `.deb` packages and PyCoral wheel in `build/edgetpu/dist/`, created by building `edgetpu/` ([steps](litert_pycoral.md#build)).
- Docker, `sgdisk`, `partprobe`, `mkimage` (u-boot-tools), `e2fsprogs`, `python3`, SSH, `gzip`, and enough backup space on the PC. The board needs network access.
- Run host commands from the repository root. Set `export CORAL_IP=<board-ip>` if automatic detection fails.

## 1. Prepare the rootfs

On the PC, export the arm64 Debian base image and transfer it to the original Mendel system:

```bash
mkdir -p build
docker pull --platform linux/arm64 debian:13
docker create --platform linux/arm64 --name coral-debian13-base debian:13
docker export -o build/debian13-arm64-base.tar coral-debian13-base
docker rm coral-debian13-base
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  build/debian13-arm64-base.tar:base.tar \
  kernel/debian13/prepare-rootfs.sh:prepare-rootfs.sh
for f in build/edgetpu/dist/libedgetpu1-std_*_arm64.deb build/edgetpu/dist/libedgetpu-dev_*_arm64.deb \
         build/edgetpu/dist/pycoral-*.std-cp313-cp313-linux_aarch64.whl; do
  CORAL_DEPLOY_DIR=/home/mendel/debian13-build/edgetpu-dist scripts/deploy.sh "$f:$(basename "$f")"
done
```

Log into the board, for example with `mdt shell`, and run the following. The output directory must not exist; partial files are not automatically removed on failure.

```bash
sudo bash /home/mendel/debian13-build/prepare-rootfs.sh \
  /home/mendel/debian13-build/base.tar /home/mendel/debian13-build/rootfs \
  /home/mendel/debian13-build/edgetpu-dist
```

For the max variant of libedgetpu, replace `std` with `max` in the transfer above and append `max --accept-max-warning` to the `prepare-rootfs.sh` command. max makes a USB Accelerator run hot, so read the [warning](litert_pycoral.md#switching-between-std-and-max) first. The default is std.

The result includes the existing account password hash, SSH public keys, NetworkManager profiles, board Wi-Fi firmware, kernel modules, and mdt services, plus the installed libedgetpu `.deb` packages and the PyCoral venv. The rootfs and archive contain private configuration.

On the PC, export the prepared rootfs; the board's sudo password is entered at the terminal and is not saved:

```bash
kernel/debian13/export-rootfs.sh /home/mendel/debian13-build/rootfs build/debian13-rootfs.tar
```

## 2. Create and boot a trial SD card

Extract `recovery.img` from the [official Coral flash package](https://coral.ai/docs/dev-board/reflash/). On the PC, identify the expendable card with `lsblk` and unmount all its partitions. `<sd-device>` is the **whole disk to erase**, for example `/dev/sda`:

```bash
sudo kernel/debian13/write-sd.sh --write <sd-device> <recovery.img> \
  build/debian13-rootfs.tar kernel/out/arch/arm64/boot/Image \
  kernel/out/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dtb
```

This command erases the selected disk. Power off, insert the trial card, set the switches to SD mode (1 ON, 2 OFF, 3 ON, 4 ON), and monitor the serial console during boot. Verify Wi-Fi, SSH, `mdt devices`, and inference with a real model using `python` in the activated venv. APT signature checks may fail until the clock synchronizes.

## 3. Back up eMMC to the PC

While the board runs from the trial SD, run the following on the PC with a new backup directory:

```bash
kernel/debian13/backup-emmc.sh backups/emmc-before-debian13
```

The script prompts for the board's sudo password, compresses the eMMC user area and boot areas 0 and 1, and checks decompressed sizes and checksums. Backups contain private data. The backup from this migration is in `backups/emmc-before-debian13/`; `SHA256SUMS` can be used to recheck it. The separate `/home` SD card is **not** included. Restoration requires booting from a different device and checking the target and boot-area write protection.

## 4. Install to eMMC

After verifying both the backup and trial boot, transfer the installer:

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/install-emmc.sh:install-emmc.sh
```

Log into the board while it is running from the trial SD and run the following. It formats the eMMC root partition. It checks the existing eMMC `/boot` read-only and proceeds only if its kernel and DTB match the trial SD. It does not change the partition table or eMMC U-Boot.

```bash
sudo bash /home/mendel/debian13-build/install-emmc.sh --write-emmc
sudo poweroff
```

Disconnect power, set eMMC mode (1 ON, 2 OFF, 3 OFF, 4 OFF), and boot. Verify `findmnt /`, `findmnt /boot`, `mdt devices`, and PyCoral inference. Keep the trial SD for recovery.

## 5. Restore the original `/home` SD

Shut down, disconnect power, replace the trial card with the original home card, and boot in eMMC mode. Verify the UUID with `lsblk -f` and transfer the script from the PC:

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/restore-home.sh:restore-home.sh
```

Log into the board and run the commands below. Existing SD files are not overwritten; new files from the eMMC `/home` are copied. If a PyCoral venv (`~/.litert`) already exists on the SD, it is preserved without merging. If the SSH keys differ, the script stops so they can be reviewed and merged manually.

```bash
sudo bash /home/mendel/debian13-build/restore-home.sh --mount-home
sudo reboot
```

After reboot, verify `findmnt /home`, the original files, SSH, and inference. The previous `fstab` is saved as `/etc/fstab.before-home-sd`.

For what was checked with the reusable scripts, see "Difference from the setup at migration time" at the top.
