# Move /home to SD Card

## Overview

The Coral Dev Board's eMMC (7.3 GB) is partitioned by default into / (5.1 GB) and /home (2.0 GB).
The /home partition is too small for large files such as AI models.
The procedure on this page repartitions the eMMC into two partitions, /boot and /, and mounts an SD card as /home.
The procedure is for Mendel Linux. For how the /home SD card is handled in the migration to Debian 13, see [Migrating the Coral Dev Board to Debian 13](../technical/debian13_migration.md).

!!! warning "Data on the eMMC Is Not Carried Over"
    This procedure replaces the partition table of the eMMC and rewrites the rootfs (step 5). The data that was in / and /home on the eMMC is not carried over. The /home that step 7 copies to the SD card is the /home inside the rewritten rootfs.
    Before you start, back up the data you need to another medium (for example, the host PC), and confirm that you can read it back from the backup. Restore the backed-up data in step 7, after the SD card is mounted as /home. This page does not include the backup and restore commands, because they depend on the amount of data and on where you store it.

### Final Configuration

| Device | Mount point | Size | Purpose |
|---|---|---|---|
| mmcblk0p1 (eMMC) | /boot | 128 MB | Boot partition |
| mmcblk0p2 (eMMC) | / | about 7.1 GB | Root filesystem |
| mmcblk1p1 (SD) | /home | Capacity of the SD card | Home directory |

## Prerequisites

- SD card (16 GB or larger recommended)
- USB serial adapter (for the U-Boot console)
- USB-C cable (connected to the OTG port, for fastboot)
- `fastboot` installed on the host PC

## 1. Obtain the Flash Package

Download and extract the Mendel Linux flash package.

```bash
curl -O https://dl.google.com/coral/mendel/enterprise/enterprise-eagle-20211117215217.zip
unzip enterprise-eagle-20211117215217.zip
```

The package contains the following files.

| File | Description |
|---|---|
| `recovery.img` | U-Boot image (for booting from the SD card) |
| `u-boot.imx` | Bootloader |
| `boot_arm64.img` | Kernel + initramfs |
| `rootfs_arm64.img` | Root filesystem (Android sparse image) |
| `partition-table-8gb.img` | Default GPT partition table |
| `flash.sh` | Flash script |

## 2. Create a Custom Partition Table

Change the default eMMC partition layout (boot + misc + home + rootfs) to a 2-partition layout (boot + rootfs).
Create a custom GPT for this layout.

```bash
# Create a virtual disk that matches the eMMC size (8 GB eMMC = 15269888 sectors)
truncate -s $((15269888 * 512)) disk-custom.img

# Create the partition table
sgdisk -Z disk-custom.img
sgdisk \
  -n 1:16384:278527 -t 1:8300 -c 1:boot \
  -n 2:278528:0 -t 2:8300 -c 2:rootfs \
  disk-custom.img
```

!!! warning "PARTUUID Must Match"
    The kernel identifies the root partition by PARTUUID.
    You must check the PARTUUID of the rootfs partition in the original partition table and set the same value in the custom GPT. This procedure also sets the boot partition to the same value as in the original partition table.

    ```bash
    # Show the number, name and PARTUUID of each partition in the original partition table (parse the GPT with Python)
    python3 -c "
    import uuid
    with open('enterprise-eagle-20211117215217/partition-table-8gb.img', 'rb') as f:
        data = f.read()
    for i in range(128):
        entry = data[1024 + i * 128 : 1024 + (i + 1) * 128]
        if len(entry) < 128 or entry[:16] == bytes(16):
            continue
        name = entry[56:128].decode('utf-16-le').rstrip('\x00')
        print(i + 1, name, uuid.UUID(bytes_le=entry[16:32]))
    "
    ```

    The output has four lines: `boot`, `misc`, `home` and `rootfs`. Specify the PARTUUID on the `boot` line for `-u 1:` and the PARTUUID on the `rootfs` line for `-u 2:`.

    ```bash
    sgdisk -Z disk-custom.img
    sgdisk \
      -n 1:16384:278527 -t 1:8300 -c 1:boot \
      -u 1:<boot PARTUUID> \
      -n 2:278528:0 -t 2:8300 -c 2:rootfs \
      -u 2:<rootfs PARTUUID> \
      disk-custom.img
    ```

Extract the GPT image from the virtual disk.

```bash
dd if=disk-custom.img of=partition-table-custom.img bs=512 count=34
dd if=disk-custom.img of=partition-table-custom.img bs=512 \
  skip=$((15269888 - 33)) count=33 seek=34
```

## 3. Modify fstab

Modify fstab in the rootfs image to match the new partition layout.

This step requires `simg2img` / `img2simg` (from the `android-sdk-libsparse-utils` package).

```bash
sudo apt install android-sdk-libsparse-utils
```

```bash
# Convert the sparse image to a raw image
simg2img enterprise-eagle-20211117215217/rootfs_arm64.img rootfs_raw.img

# Mount it and modify fstab
sudo mkdir -p /mnt/rootfs
sudo mount -o loop rootfs_raw.img /mnt/rootfs
```

Replace fstab with the following contents.

```bash
sudo tee /mnt/rootfs/etc/fstab << 'EOF'
/dev/mmcblk0p2 / ext4 noatime,defaults 0 1
/dev/mmcblk0p1 /boot ext2 noatime,defaults 0 2
tmpfs /var/log tmpfs defaults 0 0
EOF
```

```bash
sudo umount /mnt/rootfs

# Convert the raw image back to a sparse image
img2simg rootfs_raw.img rootfs_custom.img
```

## 4. Boot from SD Card

Write recovery.img to the SD card. `dd` overwrites the contents of the device you specify. Before writing, check with `lsblk` that `<device>` is the SD card and that none of its partitions is mounted. If a partition is mounted, unmount it before writing.

```bash
# <device> is the device path of the SD card (e.g., /dev/sda)
sudo dd if=enterprise-eagle-20211117215217/recovery.img of=<device> bs=4M status=progress
sync
```

Set up the board in the following order.

1. Power off the board.
2. Set the boot switches to SD mode.

    | Switch | 1 | 2 | 3 | 4 |
    |---|---|---|---|---|
    | SD mode | ON | OFF | ON | ON |

3. Insert the SD card.
4. Connect the USB serial adapter.
5. Connect the USB-C cable to the OTG port.
6. Power on the board.

When the U-Boot prompt (`=>`) appears on the serial console (115200 bps), enter the following command.

```
fastboot 0
```

## 5. Flash the eMMC

Flash the eMMC from the host PC with fastboot. Between the steps, you need to enter a command on the serial console.

```bash
# Step 1: Write the bootloader
sudo fastboot flash bootloader0 enterprise-eagle-20211117215217/u-boot.imx
sudo fastboot reboot-bootloader
# → Enter fastboot 0 on the serial console

# Step 2: Write the custom partition table
sudo fastboot flash gpt partition-table-custom.img
sudo fastboot reboot-bootloader
# → Enter fastboot 0 on the serial console

# Step 3: Write the kernel and rootfs
sudo fastboot flash boot enterprise-eagle-20211117215217/boot_arm64.img
sudo fastboot flash rootfs rootfs_custom.img
sudo fastboot reboot
```

## 6. Boot from eMMC

1. Power off the board.
2. Remove the SD card.
3. Set the boot switches back to eMMC mode.

    | Switch | 1 | 2 | 3 | 4 |
    |---|---|---|---|---|
    | eMMC mode | ON | OFF | OFF | OFF |

4. Power on the board.

After boot, check the filesystem layout.

```bash
df -h
```

The expected output is as follows.

```
Filesystem      Size  Used Avail Use% Mounted on
/dev/root       7.1G  1.5G  5.3G  22% /
...
/dev/mmcblk0p1  124M   30M   88M  26% /boot
```

## 7. Mount SD Card as /home

Insert the SD card into the board, and set it up for /home with the following commands. `fdisk` and `mkfs.ext4` erase the contents of the SD card. Before running them, check with `lsblk` that `/dev/mmcblk1` is the SD card (the eMMC is about 7.3 GB) and that none of its partitions is mounted.

```bash
# Create a partition
sudo fdisk /dev/mmcblk1 << 'EOF'
n
p
1


w
EOF

# Format it as ext4
sudo mkfs.ext4 -L home /dev/mmcblk1p1

# Copy the current /home
sudo mkdir -p /mnt/sd
sudo mount /dev/mmcblk1p1 /mnt/sd
sudo rsync -aAX /home/ /mnt/sd/

# Add an entry to fstab
echo '/dev/mmcblk1p1 /home ext4 noatime,nosuid,nodev,defaults 0 3' | sudo tee -a /etc/fstab

# Mount it
sudo umount /mnt/sd
sudo mount /home
```

If you backed up data before starting, restore it to /home here. After restoring, check the owner and the permissions (see [/home permissions are broken](#home-permissions)).

Check the result of the mount.

```bash
df -h
```

The expected output is as follows.

```
Filesystem      Size  Used Avail Use% Mounted on
/dev/root       7.1G  1.5G  5.3G  22% /
...
/dev/mmcblk0p1  124M   30M   88M  26% /boot
/dev/mmcblk1p1  234G   61M  222G   1% /home
```

## Verification

Verify the mdt connection, and that an app can be deployed and run.

```bash
# Run from the host PC
mdt devices
coral cmake --build build/<app> --target deploy
coral cmake --build build/<app> --target run
```

!!! note "Hostname Change"
    Re-flashing the eMMC changes the board's hostname.
    Check the new hostname with `mdt devices`.

## Troubleshooting

### Boot hangs at "Waiting for root device PARTUUID=..."

The PARTUUID of the rootfs partition in the custom GPT does not match the value in the original partition table.
Review the steps in "2. Create a Custom Partition Table" and set the correct PARTUUID.

### Boot times out with "A start job is running for /dev/mmcblk0p3"

The fstab still has a line that refers to a partition from before the change (/dev/mmcblk0p3).
Follow the steps in "3. Modify fstab" to fix fstab in the rootfs image.

### Device names mmcblk0 / mmcblk1 are swapped

When the board boots from the SD card, the device numbers may be swapped.
Check the sizes with `lsblk` and identify the correct device.

- eMMC: about 7.3 GB
- SD card: depends on the card capacity

### /home permissions are broken { #home-permissions }

When copying with rsync, specify the `-aAX` options.
If the ownership or permissions are wrong, fix them with the following commands.

```bash
sudo chown -R mendel:mendel /home/mendel
sudo chmod 755 /home/mendel
```
