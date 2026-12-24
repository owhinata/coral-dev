# Migrating the Coral Dev Board to Debian 13

This page records the migration of an original Coral Dev Board (i.MX 8MQ / Phanbell) from Mendel Linux 5 on the eMMC to Debian 13, and gives the steps to reproduce the same setup. First, boot Debian 13 from a separate SD card (the trial SD card) and check it. Next, back up the eMMC to the PC, and then rewrite the eMMC. Finally, restore the original `/home` SD card.

!!! warning "Board-specific scripts"
    The scripts on this page assume the partition layout and UUIDs of the board used for this migration. `install-emmc.sh` and `restore-home.sh` exit with an error on a different layout. Before using them on another board, connect a serial console, check the board's layout with `lsblk -f`, and modify the scripts.

## Verified setup and limitations

| Component | Result |
|---|---|
| `/` | eMMC `mmcblk0p2`, Debian 13.7 |
| `/boot` | eMMC `mmcblk0p1`, existing U-Boot and mainline 7.3.0-imx-coral+ |
| `/home` | Original SD card `mmcblk1p1`, UUID `395738a2-5c37-4441-aa21-78126cbb9a0c` |
| Wi-Fi / mdt | Wi-Fi connection, `mdt devices`, and `mdt exec` verified |
| Edge TPU / PyCoral | Inference as a normal user through `/dev/apex_0` verified |
| Time | `systemd-timesyncd` used because the RTC does not work |

The USB gadget services started, but mdt over USB was not tested. Debian's system `python3` is version 3.13.

The Edge TPU is used through libedgetpu and PyCoral built for LiteRT. The migration script installs the `libedgetpu1-std` and `libedgetpu-dev` `.deb` packages system-wide. It also creates a venv in `/home/mendel/.litert` and installs `ai-edge-litert` and PyCoral into it. See [PyCoral on LiteRT and Python 3.13](litert_pycoral.md) for the build steps and how it works. To use it, run the following commands on the board.

```bash
source ~/.litert/bin/activate
python -c 'import numpy, PIL.Image, ai_edge_litert, pycoral.utils.edgetpu'
```

!!! note "Difference from the setup at migration time"
    When this migration was performed, the board used Python 3.7 and the old PyCoral / libedgetpu copied from Mendel, in `~/.venvs/pycoral`. The board was later changed to the setup above, and the scripts were changed to match. The changed scripts were verified to the following extent.

    - `prepare-rootfs.sh` was run from start to finish on the migrated Debian board and succeeded. For this run, only the existence check for `/lib/firmware/bdwlan30.bin`, which identifies Mendel, was removed. The pre-migration eMMC backup (Mendel) contains that file and every other file that the script reads.
    - In a chroot of the generated rootfs, classification and detection on the Edge TPU ran from its `~/.litert` (Scarlet Macaw 0.78516, 2nd inference 2.84 ms).
    - The rootfs was exported to the PC. The archive passed the archive checks of `write-sd.sh`.

    - `write-sd.sh` wrote that rootfs to the trial SD card, and the board booted from it. The Wi-Fi connection, `mdt devices`, access to `/dev/apex_0` as a normal user, and classification and detection on the Edge TPU (Scarlet Macaw 0.78516, 2nd inference 2.95 ms) were verified.

    - With the board booted from that SD card, `install-emmc.sh` rewrote the eMMC rootfs. The board then booted from the eMMC, and inference was verified.
    - `restore-home.sh` merged the files of the eMMC `/home` into the original `/home` SD card and mounted the card on `/home`. After a reboot, the `/home` mount, `mdt devices`, classification, detection, and imprinting (Top-1 98 %) were verified.

    - Later, the Mendel rootfs extracted from the pre-migration eMMC backup was booted from the trial SD card. For this, only the `fstab` lines that refer to the eMMC and the service that writes U-Boot were disabled. The unmodified `prepare-rootfs.sh` was run on that Mendel system and succeeded. This was the script with `git`, `vim`, `less`, and `patch` added to the apt package list. The generated rootfs contained these packages, classification on the Edge TPU ran in a chroot (Scarlet Macaw 0.78516, 2nd inference 2.84 ms), and the archive passed the checks of `write-sd.sh`.

    - After camera support (`v4l-utils`, the `video` group, the camera kernel modules) was added, Mendel was booted from the trial SD card in the same way, and the unmodified `prepare-rootfs.sh` was run. `write-sd.sh` wrote that rootfs to the trial SD card, and the board booted from it. `running`, Wi-Fi, `/dev/apex_0`, classification (Scarlet Macaw 0.78516, 2.9 ms), camera capture as the `mendel` user, and classification of camera video on the Edge TPU (25.0 fps) were verified.

    - Next, with the board booted from that SD card, `install-emmc.sh` rewrote the eMMC rootfs, and the board booted from the eMMC. `restore-home.sh` mounted the `/home` SD card. After a reboot, the `/home` mount, `running`, classification and detection (Scarlet Macaw 0.78516, tie 0.840 / person 0.805), camera capture, and classification of camera video on the Edge TPU (25.0 fps) were verified.

    - After the Wi-Fi regulatory database (`wireless-regdb`), the camera pixel clock fix (patch `0021`), the packages for edgetpuvision, and the max variant of libedgetpu were added, `prepare-rootfs.sh` was run from start to finish with the max variant on the migrated Debian board (only the existence check for `/lib/firmware/bdwlan30.bin` was removed). `export-rootfs.sh` and `write-sd.sh` wrote that rootfs to the trial SD card, and the board booted from it. `running`, the Wi-Fi connection on 5 GHz channel 100 (DFS), `/dev/apex_0`, camera capture (30.0 fps, no stale rows in 120 frames), five PyCoral examples, and edgetpuvision detection (30.0 fps without a display, and a response from the streaming server) were verified.

    - Next, with the board booted from that SD card, `install-emmc.sh` rewrote the eMMC rootfs, and the board booted from the eMMC. `restore-home.sh` mounted the `/home` SD card. After a reboot, the `/home` mount, `running`, the Wi-Fi connection on channel 100, camera capture, seven PyCoral examples (including transfer learning), and edgetpuvision detection (30.0 fps without a display) were verified. HDMI was then connected while the board was running (hot-plug), and the edgetpuvision on-screen display (30.0 fps for both detection and classification) and `mdt devices` were also verified.

    `backup-emmc.sh` was not rerun.

## Prerequisites

- A serial console, a **trial SD card** (8 GB or larger; a card separate from the `/home` card that can be erased), and the existing `/home` SD card.
- The original Mendel environment with the `mendel` user's SSH key, the Wi-Fi configuration, `mdt-services`, and `usb-gadget`. `prepare-rootfs.sh` copies these, so it cannot create a new rootfs from the migrated Debian alone.
- The 7.3.0-imx-coral+ kernel of the [mainline kernel port](linux_mainline_port.md) running on the original board, with its Image and DTB in `kernel/out/`. The Wi-Fi board data and the DTB are the ones specific to the board.
- The `.deb` packages and the PyCoral wheel in `build/edgetpu/dist/`, created by building `edgetpu/` ([steps](litert_pycoral.md#build)).
- On the PC: Docker, `sgdisk`, `partprobe`, `mkimage` (u-boot-tools), `e2fsprogs`, `python3`, SSH, `gzip`, and enough free space to store the backup. The board must be connected to a network.
- Run the PC commands from the repository root. If the board's IP address cannot be detected automatically, set it with `export CORAL_IP=<board-ip>`.

## 1. Prepare the rootfs

On the PC, get the arm64 Debian base image and transfer it to the original Mendel board. Getting the image requires network access.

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

Log in to the board, for example with `mdt shell`, and run the following command. Specify an output directory that does not exist. If the script fails, the files created up to that point are not removed automatically.

```bash
sudo bash /home/mendel/debian13-build/prepare-rootfs.sh \
  /home/mendel/debian13-build/base.tar /home/mendel/debian13-build/rootfs \
  /home/mendel/debian13-build/edgetpu-dist
```

For the max variant of libedgetpu, replace `std` with `max` in the transfer commands above and append `max --accept-max-warning` to the `prepare-rootfs.sh` command. The max variant makes a USB Accelerator run hot, so read the [warning](litert_pycoral.md#std-max) before specifying it. The default is the std variant.

The script copies the password hash of the board's existing account, the SSH public keys, the NetworkManager connection profiles, the Wi-Fi firmware, the kernel modules, and the mdt services into the rootfs. It also installs the libedgetpu `.deb` packages and the PyCoral venv into the rootfs. The rootfs and the tar archive created in the next step contain secrets such as the connection profiles, so handle them with care.

On the PC, get the rootfs from the board. Enter the board's sudo password at the terminal. The script does not save the password.

```bash
kernel/debian13/export-rootfs.sh /home/mendel/debian13-build/rootfs build/debian13-rootfs.tar
```

## 2. Create and boot a trial SD card

Extract `recovery.img` from the [official Coral flash package](https://coral.ai/docs/dev-board/reflash/). On the PC, identify the device of the trial SD card with `lsblk` and unmount all of its partitions. For `<sd-device>` in the following command, specify the device of the **whole card to erase** (for example, `/dev/sda`).

```bash
sudo kernel/debian13/write-sd.sh --write <sd-device> <recovery.img> \
  build/debian13-rootfs.tar kernel/out/arch/arm64/boot/Image \
  kernel/out/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dtb
```

This command erases the contents of the specified disk. When the write finishes, power off the board, insert the trial SD card, and set the boot switches to SD mode (1 ON, 2 OFF, 3 ON, 4 ON). Boot the board while watching the log on the serial console. After boot, verify Wi-Fi, SSH, `mdt devices`, and inference with a real model using `python` in the activated venv. Until the clock is synchronized, APT signature verification may fail.

## 3. Back up eMMC to the PC

While the board is booted from the trial SD card, run the following command on the PC. Specify a backup directory that does not exist. After you enter the board's sudo password, the script compresses and saves the eMMC user area and boot areas 0 and 1 separately, and verifies the decompressed sizes and the checksums. The backup contains personal data.

```bash
kernel/debian13/backup-emmc.sh backups/emmc-before-debian13
```

The backup from this migration is in `backups/emmc-before-debian13/` and can be verified again with `SHA256SUMS`. It is a backup of the eMMC and does not include the data on the separate `/home` SD card. To restore it, boot from a device other than the eMMC, such as the trial SD card, and check the target device and the write protection of the boot areas.

## 4. Install to eMMC

After verifying that the backup succeeded and that the board boots from the trial SD card, transfer the script from the PC.

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/install-emmc.sh:install-emmc.sh
```

Log in to the board while it is booted from the trial SD card, and run the following commands. The script formats the eMMC root partition and copies the rootfs of the trial SD card to it. Before that, it mounts the existing eMMC `/boot` read-only and continues only if its kernel and DTB match those on the trial SD card. It does not change the partition table or the U-Boot on the eMMC.

```bash
sudo bash /home/mendel/debian13-build/install-emmc.sh --write-emmc
sudo poweroff
```

Disconnect power, set the boot switches back to eMMC mode (1 ON, 2 OFF, 3 OFF, 4 OFF), and boot. Verify `findmnt /`, `findmnt /boot`, `mdt devices`, and inference with PyCoral. The trial SD card can be kept for recovery.

## 5. Restore the original `/home` SD

Shut down the board, disconnect power, replace the trial SD card with the original `/home` SD card, and boot in eMMC mode. Check the UUID of the SD card with `lsblk -f`, and transfer the script from the PC.

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/restore-home.sh:restore-home.sh
```

Log in to the board and run the following commands. The script does not overwrite existing files on the SD card. It copies only the files that exist only in the eMMC `/home` to the SD card. If a PyCoral venv (`~/.litert`) already exists on the SD card, the script does not merge the eMMC venv into it and keeps the venv on the SD card as it is. If the SSH keys differ between the eMMC and the SD card, the script exits with an error. Review the contents, and then merge them manually.

```bash
sudo bash /home/mendel/debian13-build/restore-home.sh --mount-home
sudo reboot
```

After the reboot, verify `findmnt /home`, the original data, SSH, and inference. The `fstab` from before the change is saved as `/etc/fstab.before-home-sd`.

For the extent to which the changed scripts were verified, see "Difference from the setup at migration time" at the top.
