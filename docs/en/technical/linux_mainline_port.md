# Porting Mainline Linux 7.3

This page records how mainline Linux 7.3 was brought up on the Coral Dev Board (first generation, i.MX 8MQ / Phanbell) with the on-board Edge TPU and Wi-Fi working.
At the time of the port, the Mendel Linux 5.3 (Eagle) rootfs and U-Boot were kept as they were, and only the kernel, DTB and modules were replaced. The rootfs has since been migrated to Debian 13 ([Migrating the Coral Dev Board to Debian 13](debian13_migration.md)).

## Results

| Item | Mendel (4.14.98-imx) | Mainline 7.3.0-imx-coral+ |
|---|---|---|
| Boot (eMMC rootfs, systemd, login) | OK | OK |
| Edge TPU (PCIe 1ac1:089a) | Gen2 x1, apex/gasket | Gen2 x1, apex/gasket (out-of-tree modules) |
| PyCoral classify_image.py (parrot.jpg) | Scarlet Macaw 0.75781, Edge TPU inference time (2nd run) 3.37 ms | Scarlet Macaw 0.75781, Edge TPU inference time (2nd run) 2.85 ms |
| mobilenet_v2, 1000 consecutive inferences | Not measured | 3.15 ms each, 0 output mismatches, identical after two reboots |
| Wi-Fi (QCA6174) | Qualcomm proprietary driver | ath10k, connects to the access point, reachable over mdt and SSH |
| USB OTG gadget (mdt) | OK | OK (super-speed, detected by mdt; patch required) |
| USB-A host | OK | OK (mouse, and USB Accelerator at SuperSpeed; patch required) |
| CSI camera (OV5645) | Not tested | OK (30 fps at 1280 × 960 and 1920 × 1080, 15 fps at 2592 × 1944; patch required) |
| eMMC | HS400 | HS200 (pinned, because HS400 tuning is unstable) |
| Reboot (`reboot`) | OK | OK (via WDOG; patch required) |
| GPU (GC7000) | OK | OK (etnaviv + Mesa, OpenGL ES 2.0; `kmscube` ran at 60 fps at 1920 × 1080; patch required) |
| HDMI output | OK | OK (1920 × 1080 and 1280 × 720; 720 × 480 flickers; patch required) |
| VPU | OK | Not supported |

## Working Directory

The files for the port are in `kernel/` in this repository. The source trees (`kernel/linux`, `kernel/gasket-driver`) and the build output are ignored by Git.

| File | Purpose |
|---|---|
| `kernel/docker/Dockerfile` | Cross-build environment (Ubuntu 24.04 + gcc-aarch64-linux-gnu). The ARM GNU 8.3 toolchain used for Mendel cannot build Linux 7.x |
| `kernel/coral.config` | Kconfig fragment merged into the arm64 defconfig |
| `kernel/build.sh` | Runs `config` / `kernel` / `gasket` / `install` inside the container |
| `kernel/deploy.sh` | Transfers the Image, DTBs and modules to the board and installs them (under versioned file names, so the Mendel kernel files are not changed) |
| `kernel/uboot-boot.py` | Drives U-Boot over the serial console to boot the new kernel once and record the boot log |
| `kernel/boot/boot.cmd`, `kernel/install-bootscr.sh` | U-Boot script that boots mainline by default (with a fallback to Mendel), and the script that installs it on the board |
| `kernel/patches/` | Patches for mainline and gasket-driver |

## Procedure

### 1. Build

```bash
git clone --depth 1 --branch v7.3 \
  https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git kernel/linux
git clone --depth 1 https://github.com/google/gasket-driver.git kernel/gasket-driver
(cd kernel/linux && git am ../patches/00*.patch)
(cd kernel/gasket-driver && git apply ../patches/gasket-driver-linux-7.3.patch)

kernel/build.sh image     # build the Docker image
kernel/build.sh all       # config + Image/modules/dtbs + gasket + module staging
```

`CONFIG_LOCALVERSION="-imx-coral"` is set because Mendel's `/usr/bin/usb-gadget-start.sh` identifies the board by checking whether the output of `uname -r` contains `imx`.

### 2. Deploy

```bash
kernel/deploy.sh
```

The script installs the build artifacts as `/boot/Image-<ver>`, `/boot/imx8mq-phanbell-<ver>.dtb` and `/lib/modules/<ver>/`.
Enter the board's sudo password at the terminal (or set it in the `CORAL_SUDO_PASSWORD` environment variable). `/boot` has little free space, so the script removes the old kernel image before it writes the new one.
It does not change the `/boot/Image` symlink (Mendel kernel) or the Mendel DTBs.

### 3. Make 7.3 the default kernel

```bash
kernel/install-bootscr.sh
```

The script compiles `kernel/boot/boot.cmd` into boot.scr with `mkimage` and replaces `/boot/boot.scr` on the board (it keeps the original boot.scr as `/boot/boot.scr.mendel-orig`).
The new boot script boots mainline when it can load `Image-7.3.0-imx-coral+` and the matching DTB. Otherwise, it falls back to the original Mendel boot flow (DTB selection by baseboardid, overlays.txt, M4).
To go back to booting Mendel, copy `/boot/boot.scr.mendel-orig` over `/boot/boot.scr`, or rename `Image-7.3.0-imx-coral+`.

The board boots from eMMC (`/` = mmcblk0p2, `/boot` = mmcblk0p1). The SD card (mmcblk1) is used only for `/home`.

### 4. One-shot manual boot (for testing)

```bash
kernel/uboot-boot.py --version 7.3.0-imx-coral+ --port /dev/ttyUSB0 --reboot --linger 60
```

The script interrupts U-Boot autoboot and runs the commands below. The Mendel U-Boot environment has a CRC error and uses the default values, in which `fdt_addr` is not defined. The script therefore gives the addresses explicitly.
A mainline Image is about 51 MB and would overlap the DTB address that Mendel uses, 0x43000000, so the DTB is loaded at 0x48000000.

```
ext2load mmc 0:1 0x40480000 Image-7.3.0-imx-coral+
ext2load mmc 0:1 0x48000000 imx8mq-phanbell-7.3.0-imx-coral+.dtb
setenv bootargs console=ttymxc0,115200 earlycon=ec_imx6q,0x30860000,115200 root=PARTUUID=<rootfs> rootfstype=ext4 rw rootwait net.ifnames=0 sysrq_always_enabled panic=10
booti 0x40480000 - 0x48000000
```

## Findings

### Device Tree: no PCIe at all

The mainline `arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts` has no PCIe nodes, so neither the Edge TPU nor Wi-Fi is enabled as it is.
The following was added based on the differences from the Google DT (`fsl-imx8mq-som.dtsi`) (`patches/0001`, `0002`, `0003`).

| Item | Google DT | Mainline implementation |
|---|---|---|
| Edge TPU (PCIe1 @33c00000) | `ext_osc = <1>`, `reset-gpio` gpio3 18, `vph-supply` LDO7 | The `pcie_bus` clock is described as a 100 MHz `fixed-clock`. `reset-gpio` and `vph-supply` are the same |
| Edge TPU power | `reg_apex` (gpio3 15, always-on, 500 ms) | The same settings, ported as a `regulator-fixed` |
| Wi-Fi (PCIe0 @33800000) | `ext_osc = <0>`, `disable-gpio` gpio3 11 (WL_REG_ON), `reset-gpio` gpio3 10 | See "Internal reference clock for the Wi-Fi PCIe port" below. WL_REG_ON is described with a `regulator-fixed` and `vpcie-supply` |

### Internal reference clock for the Wi-Fi PCIe port

With `ext_osc = 0`, the Google driver runs the PHY from the 100 MHz clock inside the CCM (GPR14 `REF_USE_PAD = 0`). It outputs the REFCLK for the Wi-Fi module from the ANAMIX PLLOUT (SYS_PLL1 800 MHz / 8) on the GPIO1_IO00 pin.
The mainline `imx8mq_pcie_init_phy()` assumes an external oscillator and always sets `REF_USE_PAD`. This left the PHY without a clock, a register access stalled the AXI bus, and the whole system hung (the boot log stopped right after iATU detection).

The fix is as follows (`patches/0003`).

- `pci-imx6.c`: reads the `fsl,refclk-pad-mode` property, the same one as in the PHY binding for i.MX8MM/8MP, and clears `REF_USE_PAD` when the value is `IMX8_PCIE_REFCLK_PAD_UNUSED`. Without the property, the behavior is unchanged.
- DTS: specifies the existing mainline clock `IMX8MQ_CLK_MON_CLK2_OUT` as `pcie_bus`. `assigned-clocks` sets `IMX8MQ_CLK_MON_SEL` → `IMX8MQ_CLK_MON_SYS_PLL1_DIV` (100 MHz), and `MX8MQ_IOMUXC_GPIO1_IO00_ANAMIX_REF_CLK_32K` is added to the pinmux settings.

### ath10k board data and MAC address

- The `board-2.bin` in linux-firmware has no entry for the subsystem ID of this board's Wi-Fi module (0000:0000). When ath10k fell back to the generic `board.bin`, `wmi command timeout` errors occurred continuously right after initialization.
  Copying `/lib/firmware/bdwlan30.bin`, the board data for the Qualcomm driver that ships with Mendel, to `/lib/firmware/ath10k/QCA6174/hw3.0/board.bin` resolved the errors (the original file is kept as `board.bin.mendel-orig`; Mendel does not use this file).
- ath10k uses the MAC address in the OTP (`e8:e8:b7:…`). The NetworkManager connection profile of Mendel, however, is bound to the MAC address that Google assigned (`7c:d9:5c:…`).
  After a `wifi@0,0` node was added under the PCIe0 root port in the DTS to pass the MAC address in `local-mac-address`, the board connected automatically (`patches/0005`; the value is specific to the board).

### gasket / apex driver

Building google/gasket-driver (as of 2024-04) as an out-of-tree module for Linux 7.3 requires the following three changes (`patches/gasket-driver-linux-7.3.patch`).

| Change | Kernel |
|---|---|
| Remove `.llseek = no_llseek` | `no_llseek` was removed in 6.12 |
| `MODULE_IMPORT_NS("DMA_BUF")` (the argument is now a string) | 6.13 |
| `zap_vma_ptes()` → `zap_special_vma_range()` | Renamed in 7.1 (same arguments) |

### USB OTG port (gadget for mdt)

Three problems occurred together (`patches/0004`, `0005`, `0007`).

1. **Board detection in Mendel's gadget script**: `usb-gadget-start.sh` identifies the board by checking whether the output of `uname -r` contains `imx`, so `CONFIG_LOCALVERSION="-imx-coral"` is set.
2. **Type-C role**: the PTN5150 (CC logic) is strapped as a DFP (host). The mainline driver does not write the CONTROL register, so the PC became the device and no VBUS was supplied. The Google driver sets DRP and then UFP at startup.
   Code was added to the mainline `extcon-ptn5150.c` to set the port mode from the `power-role` of the `connector` child node (`sink` → UFP, `source` → DFP, `dual` → DRP). The DTS describes `connector { power-role = "sink"; data-role = "device"; }`, and dwc3 is fixed to `dr_mode = "peripheral"`.
3. **dwc3 USB3 PHY suspend**: even with the above fixed, dwc3 received no events (GEVNTCOUNT = 0, link state SS.Disabled), and the host did not detect a pull-up. A comparison of the dwc3 and PHY registers with Mendel showed only minor differences. With `snps,dis_u3_susphy_quirk` (which keeps GUSB3PIPECTL.SUSPHY clear), the connection was established. With `snps,dis_u2_susphy_quirk` alone, it was not.

### USB-A host port

On unmodified mainline, devices connected to the USB-A port did not work (`patches/0008`).

- A USB 2.0 device (a low-speed mouse) was detected, but every port reset failed with the error `usb usb1-port1: unable to enumerate USB device`.
- A USB 3.0 device (the Coral USB Accelerator) did not establish a SuperSpeed link, and failed with the same error after it fell back to USB 2.0.

As on the OTG port, the cause was the setting that lets dwc3 suspend the USB3 PHY (GUSB3PIPECTL.SUSPHY). With `snps,dis_u3_susphy_quirk` added to `&usb_dwc3_1` in the DTS, both the mouse and the USB Accelerator (SuperSpeed) were detected. This was verified by rebooting the board with DTBs that each specified one candidate property. Neither `snps,dis_enblslpm_quirk` nor `snps,dis_u2_susphy_quirk` had an effect on its own. With the former, GUSB2PHYCFG had the same value as on Mendel, but the USB-A port still did not work. On the Mendel kernel, the USB-A port works with SUSPHY set, so the dwc3 driver behaves differently in the two kernels.

The PHY driver of the Mendel kernel sets the SSC range to 4003 ppm. The mainline initialization for i.MX8MQ does not set it (it stays at the default of 4980 ppm). A kernel with this setting added was also tested. The USB Accelerator ran at SuperSpeed without the setting, however, so the patch does not include it.

During the investigation, there was a period when the USB Accelerator was not detected under either kernel. The cause was the orientation of the USB-C plug. With the cable and USB Accelerator used in the investigation, SuperSpeed signals pass in only one orientation. This also reproduced on the Mendel kernel, so it is unrelated to the kernel.

### CSI camera (Coral Camera, OV5645)

The mainline DTS does not describe the camera, and `/dev/video*` listed only the VPU decoders (`patches/0009`).

- **DTS**: `i2c2`, `mipi_csi1` (MIPI CSI-2 receiver) and `csi1` (CSI bridge) are enabled, and `ovti,ov5645` is added at address 0x3c on `i2c2`. The pin and GPIO settings follow the Google DT.
- **Kernel config**: `CONFIG_VIDEO_IMX8MQ_MIPI_CSI2` was disabled. `coral.config` enables it as a module, together with `CONFIG_VIDEO_OV5645` and `CONFIG_VIDEO_IMX7_CSI`.
- **Polarity of the power control pin**: the sensor operates when GPIO3_IO8, which the Google DT calls `pwn-gpios`, is high. While it stayed low, the sensor did not respond on I2C and the driver failed with `ov5645_write_reg: write reg error -6`. Setting the GPIOs by hand to all four combinations showed that 0x3c responded, and chip ID 0x5645 could be read, only when both GPIO3_IO8 and RESET (GPIO1_IO12) were high. The DTS uses `GPIO_ACTIVE_HIGH` for `enable-gpios` and `GPIO_ACTIVE_LOW` for `reset-gpios`.
- **Clock**: the oscillator on the camera module is described as a 24 MHz `fixed-clock`. The SoC does not supply a clock. The measured frame rate matched what the driver expects (30.0 fps), so 24 MHz was judged to be correct.
- **Pixel clock**: by default, `imx8mq.dtsi` runs the clock on the pixel output side of the MIPI CSI-2 receiver (`ui`, `CSI1_PHY_REF`) at 333 MHz. With this setting, no frames arrived from the camera on about one boot in three. The board DTS lowers the clock to 100 MHz, the same rate as the Google kernel (`patches/0021`). For details, see "No frames on some boots" below.
- **CMA**: the default 32 MiB could not hold the buffers for 2592 × 1944 (about 10 MiB per frame), and the allocation failed with `dma alloc of size 10080256 failed`. `reserved-memory` in the DTS increases it to 128 MiB.

The mainline drivers use the media controller API, so set the same format on the sensor, the MIPI CSI-2 receiver and the CSI bridge before capturing. This requires `v4l-utils`, and the user must be in the `video` group (`rootfs/build.sh` sets up both).

```bash
M=/dev/media0
F='UYVY8_1X16/1280x960'
media-ctl -d $M -V "'ov5645 1-003c':0 [fmt:$F field:none]"
media-ctl -d $M -V "'imx8mq-mipi-csi2 30a70000.csi':0 [fmt:$F field:none]"
media-ctl -d $M -V "'csi':0 [fmt:$F field:none]"
v4l2-ctl -d /dev/video0 --set-fmt-video=width=1280,height=960,pixelformat=UYVY
v4l2-ctl -d /dev/video0 --stream-mmap --stream-count=30 --stream-to=/tmp/cam.raw
```

The frame rates measured with `v4l2-ctl` were as follows.

| Resolution | Frame rate |
|---|---|
| 1280 × 960 | 30.0 fps |
| 1920 × 1080 | 30.0 fps |
| 2592 × 1944 | 15.0 fps |

The driver supports only these three modes, and other modes such as 640 × 480 cannot be selected (`pipeline start failed with -32`). The output format is UYVY. In a measurement, a loop that captured 1280 × 960 frames with OpenCV (`cv2.VideoCapture('/dev/video0', cv2.CAP_V4L2)`) and classified them on the built-in Edge TPU ran at 25.7 fps (inference took 3.2 ms per frame).

**Read speed of the capture buffers**: with the unmodified mainline driver, the CPU reads a capture buffer about 15 times slower than ordinary memory. `kernel/patches/0020` fixes this problem. The behavior described below is from before the patch was applied.

Writing to a file with `v4l2-ctl --stream-to=<file>` dropped frames in the 30 fps modes (13 to 14 of 60 frames). The cause was not the driver or the sensor, but slow reads from the capture buffers.

- Without writing to a file, and when writing to `/dev/null`, there were no gaps in the frame sequence numbers over 600 consecutive frames.
- Frames were dropped in the same way when writing to tmpfs and to the SD card, so storage speed is not the cause.
- The frame drops started after the free buffers ran out. With the default 4 buffers, about one frame in 4.5 was dropped from around frame 10. With 8 buffers, the drops started at frame 27. With 16 buffers (`--stream-mmap=16`), no frames were dropped in 60 frames.
- Copying one 1280 × 960 frame (2.46 MB) from a capture buffer took 18.8 ms (131 MB/s). Copying the same size in ordinary memory took 1.2 ms (1980 MB/s).

The capture buffers are DMA memory, and arm64 maps them into user space with a non-cacheable attribute (`MT_NORMAL_NC`). Reads from this memory are slow, and the copy and the write together take longer than one frame period (33 ms). As a result, the driver runs out of free buffers and drops frames. With a single copy per frame, 30 fps was maintained (an OpenCV loop that only fetched raw frames ran at 30.0 fps). Processing that reads the data in the buffer repeatedly had to be avoided: the frame had to be copied to ordinary memory first and processed there.

`0020` changes these buffers to cached memory. videobuf2 already has a mechanism for this (non-coherent memory). The mechanism synchronizes the CPU cache when a buffer is passed to the driver (`QBUF`) and when it is received from the driver (`DQBUF`). However, it is used only when user space specifies `V4L2_MEMORY_FLAG_NON_COHERENT` in `REQBUFS`, and neither GStreamer nor OpenCV specifies this flag. The patch therefore adds a flag to videobuf2 that makes the mechanism the default for a queue (`prefer_non_coherent_mem`), and enables it in the CSI bridge (`imx7-media-csi`).

| One 1280 × 960 frame | Without the patch | With the patch |
|---|---|---|
| Copy from the buffer | 18.8 ms (131 MB/s) | 2.9 ms (860 MB/s) |
| GStreamer `videoconvert` (UYVY → I420) | 41 ms | 3.9 ms |
| 60 frames with `v4l2-ctl --stream-to` | 13 to 14 frames dropped | no frames dropped |

With cached memory, stale data can be read if the synchronization does not take place. The following checks verified that the synchronization takes place.

- Only the first 8 rows of the buffers mapped with `mmap` were read on every frame, and each row was compared byte for byte with the same row of the earlier frames, over 120 frames (4 buffers, 30 times each). Because of sensor noise, new data does not match. No rows matched.
- As a control, when `V4L2_BUF_FLAG_NO_CACHE_INVALIDATE` and `V4L2_BUF_FLAG_NO_CACHE_CLEAN` were specified in `QBUF` to disable the synchronization, 250 to 391 of 960 rows matched an earlier frame. This shows that the check can detect stale data, and that the synchronization takes place by default.
- The check reads only the first 8 rows because, when a whole frame (2.46 MB) is read, the data is evicted from the L2 cache (1 MB), and stale data is not detected even with the synchronization disabled.

The path where the GPU imports the buffers directly (`io-mode=dmabuf` and `glupload`) does not go through the CPU cache, so this change does not affect it.

`imx7-media-csi` and `videobuf2-v4l2` are modules, so replacing these two modules and rebooting applies the change.

#### No frames on some boots

Before `patches/0021` was applied, no frames arrived from the camera on some boots. On a failing boot, the kernel printed `csi: wait last EOF timeout` every time a stream was stopped. Within the same boot, capture failed no matter how many times it was retried, and a reboot sometimes made it succeed.

- **Symptom**: on every frame, the CSI bridge detected the error that indicates that the next frame started before the transfer of the current frame finished (`BIT_ADDR_CH_ERR_INT`), and repeated its recovery processing. The driver does not log this error, so the log does not show the problem.
- **Data that arrives**: when the capture buffers were read during a failure, the pixel values were valid. However, each line was about 690 or about 970 pixels long instead of 1280 pixels. Pixels are lost in the middle of a line, so the bridge cannot finish receiving the data of one frame.
- **Ruled out**: the sensor registers, the error registers of the MIPI receiver and the configuration registers of the bridge had the same values on working boots and failing boots. Changing `hs_settle` in the range of 4 to 22 did not make a failing boot work.
- **Cause**: when only the frequency of the `ui` clock was switched within a failing boot, frames arrived every time at 100 MHz. After switching back to 333 MHz, the result changed between success and failure on each switch. In total, 333 MHz failed 10 times out of 26, and 100 MHz worked 24 times out of 24. Whether capture works is decided when the clock divider is programmed, and does not change until it is programmed again. This is why the result differs between boots and does not change within one boot.

Why pixels are lost at 333 MHz (how the state of the divider affects it) has not been identified. The pixel rate of the OV5645 is at most 84 Mpixel/s (2592 × 1944), so 100 MHz is sufficient. After `patches/0021` was applied, frames arrived on all of 15 consecutive reboots. Capture ran at the frame rates in the table above at all three resolutions.

### GPU and HDMI output

**HDMI**: on the i.MX 8M Quad, the HDMI output path is the DCSS display controller → the Cadence MHDP8501 bridge → the HDMI connector. v7.3 has the DCSS driver, but has neither the MHDP8501 driver nor the HDMI PHY driver. The [v23 series](https://lore.kernel.org/all/20260519-dcss-hdmi-upstreaming-v23-0-5615524a9c63@oss.nxp.com/) (May 2026) that NXP has posted upstream is therefore applied (`patches/0010`–`0016`; of the eight patches in the series, the one for another board is excluded).

- The device tree patch (`0016`) does not apply to v7.3 as it is. It is applied in a modified form that adds the `port` to the existing `dcss` node.
- In v7.3, the `atomic_reset` hook of bridges has been replaced with `atomic_create_state`. The driver is fixed in one place to match (`0017`).
- The board DTS enables `dcss` and `mhdp` and adds an `hdmi-connector` (`0019`).
- The MHDP8501 firmware is included in the boot image (`u-boot.imx`), and the boot ROM starts it. The kernel does not need to load the firmware (the firmware version can be checked in `/sys/kernel/debug/32c00000.bridge/firmware_version`).

**GPU supply**: etnaviv detected the GPU before this change. On the first rendering, however, the board stopped responding (no kernel messages, and no response on the serial console). The cause was that no consumer was registered for BUCK3, the GPU supply. The regulator core turned BUCK3 off as an unused regulator 30 s after boot (`buck3: disabling`). As the fix, BUCK3 is specified as the `power-supply` of the GPU power domain `pgc_gpu` (`0019`). BUCK3 is on only while the GPU is in use.

**Monitor switched off**: a monitor that is switched off signals a connection (HPD) but does not respond to EDID reads. Without a fix, the text console is created at a fallback resolution (720 × 480). The fbdev console cannot enlarge its screen size after it is created, so it stays at 720 × 480 after the monitor is switched on. In addition, the 720 × 480 output (27 MHz pixel clock) flickers on this board. The driver therefore does not report the monitor as connected until the EDID can be read, and retries the read every two seconds (`0018`). As a side effect of this change, there is no output to display devices that do not return an EDID.

**User space**: Mesa is required. `rootfs/build.sh` installs `libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube` and adds `mendel` to the `render` group. On an existing board, run the following commands.

```bash
sudo apt-get install -y --no-install-recommends libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube
sudo usermod -aG render mendel
```

Use `kmscube` to verify operation. When this was verified, HDMI was `card1` (`imx-dcss`) and the GPU was `card0` (`etnaviv`).

```bash
kmscube -D /dev/dri/card1              # shows a spinning cube; Ctrl-C to quit
kmscube -D /dev/dri/card1 -v 1280x720  # specify the resolution
```

`kmscube` exits when its standard input becomes readable. When running it as a command over SSH, keep standard input open, for example with `tail -f /dev/null | kmscube ...`.

The following was verified.

- The console was displayed at 1920 × 1080, 60 Hz, and `kmscube` ran at 60.0 fps (renderer `Vivante GC7000 rev 6214`, OpenGL ES 2.0).
- 1280 × 720 was displayed correctly, and 720 × 480 flickered (also when the EDID had been read).
- The display came up at 1920 × 1080 in each of these cases: unplugging and replugging the cable, connecting a monitor after booting without one, and switching the monitor on after booting with it off.

**Weston**: the Weston Wayland compositor (14.0.2 from Debian 13) runs. Its renderer is the GPU (`Vivante GC7000`), and `weston-simple-egl` ran at 60 fps at 1920 × 1080. `rootfs/build.sh` installs `weston` and `seatd`, and sets Weston to start automatically when the board boots.

| File | Purpose |
|---|---|
| `/etc/systemd/system/weston.service` | Starts `weston --backend=drm` as the user `mendel`. Weston gets the display and input devices through seatd (`LIBSEAT_BACKEND=seatd`). The DRM card number is not fixed, so it is looked up from `/dev/dri/by-path/platform-32e00000.display-controller-card` |
| `/etc/xdg/weston/weston.ini` | `require-outputs=none`: keeps Weston running without a monitor, and enables the output when a monitor is connected. `idle-time=0`: never blanks the screen. By default, Weston turns the output off after 300 s without input. A monitor that has lost its signal then repeats hot-plug events every few seconds, and nothing is displayed until a key or the mouse is used |
| `/etc/profile.d/weston.sh` | In login shells, when the socket of Weston exists and the user owns `/run/weston`, sets an unset or empty `XDG_RUNTIME_DIR` to `/run/weston` and an unset or empty `WAYLAND_DISPLAY` to `/run/weston/wayland-1` (an absolute path) |

Weston starts as a system service, not in a login session. For this reason, the service creates `/run/weston` (`RuntimeDirectory=weston`), and the socket is `/run/weston/wayland-1`. In a check on the board on 2026-12-24, `XDG_RUNTIME_DIR` of an SSH session was `/run/user/1000`, and `WAYLAND_DISPLAY` of a login shell was `/run/weston/wayland-1`. In a non-login shell, `WAYLAND_DISPLAY` was not set. `/etc/profile.d/weston.sh` on the board had the same contents as `rootfs/files/etc/profile.d/weston.sh`. The following is an example of starting Wayland applications over SSH.

```bash
weston-terminal &          # in a login shell (logged in with ssh), it runs as is
# in non-login shells and scripts, set the environment variables explicitly
XDG_RUNTIME_DIR=/run/weston WAYLAND_DISPLAY=wayland-1 weston-simple-egl
```

Operation with a USB mouse and keyboard, and switching the monitor on after booting with it off, have also been verified.

On an existing board, run `apt-get install weston seatd`, create the three files above with the same contents as in `rootfs/files/etc/`, and run `systemctl enable --now seatd weston`. To disable the automatic start, run `sudo systemctl disable --now weston` (the display returns to the text console). While Weston is running, it holds the display, so `kmscube` cannot be run directly.

**720 × 480 flicker (unresolved)**: of the modes tested, only 720 × 480 (27 MHz) flickered. The following items were investigated and ruled out as the cause.

| Item investigated | Result |
|---|---|
| How the pixel clock is generated. 27 MHz is the same frequency as the reference clock, so the SSCG PLL is bypassed and does not lock | Still flickers with the PLL generating 27 MHz and locked |
| Video format code in the AVI InfoFrame. The monitor's EDID lists only VIC 3 (16:9), and VIC 2 (4:3) was being sent | Still flickers with VIC 3 sent |
| Sync polarity. Of the modes tested, only 720 × 480 has negative polarity | Still flickers with positive polarity in both the DCSS and the bridge (nothing is displayed with positive polarity in the DCSS only) |
| HDMI PHY settings for 27 MHz | Same as the table in the NXP vendor kernel (lf-6.6.y) |
| DCSS timing settings, bridge mode settings | Same as the vendor kernel |

The remaining candidates are the analog settings of the HDMI PHY at low TMDS rates, or how the monitor used handles 720 × 480. This was not tested with another display device. Also, the driver fixes the color depth at 8 bits, so the same mode cannot be tested at another TMDS rate (10 / 12 bits).

Not tested: general GUI applications on Weston, HDMI audio, CEC, resolutions above 1920 × 1080, DisplayPort.

### Reboot hangs

Unmodified mainline hangs right after it prints `reboot: Restarting system`, because the PSCI SYSTEM_RESET call does not return.
The Mendel kernel also uses PSCI. However, imx2-wdt is running at shutdown (`Device shutdown: Expect reboot!`), and the WDOG resets the board one second later, so the problem does not surface.
As the fix, the priority of the imx2-wdt restart handler is raised to 192, above PSCI (129), so that the WDOG performs the reboot (`patches/0006`).

### eMMC HS400

HS400 tuning succeeded on some boots and failed on others (`mmc_select_hs400 failed, error -84` on failure). On a failing boot, the rootfs was not found and the boot stalled waiting in `rootwait`. `no-mmc-hs400` is therefore specified for `usdhc1` to pin the eMMC to HS200.

## Open Issues

- VPU is not supported, and HDMI audio has not been tested.
- The HDMI 720 × 480 (27 MHz) output flickers.
- The MHDP8501 and HDMI PHY drivers are patches under review upstream (v23). They will be replaced once the patches are merged upstream.
- The snvs RTC probe fails (-110).
- eMMC HS400 is not used because its tuning is unstable (the eMMC is pinned to HS200).
- `fsl,refclk-pad-mode`, the PTN5150 port mode setting and the WDOG priority change have not been reworked into a form that can be submitted upstream.

## References

- Google kernel: [coral/linux-imx](https://coral.googlesource.com/linux-imx/) (`arch/arm64/boot/dts/freescale/fsl-imx8mq-som.dtsi`, `drivers/pci/dwc/pci-imx6.c`)
- Mainline: [imx8mq-phanbell.dts (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts?h=v7.3), [pci-imx6.c (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/drivers/pci/controller/dwc/pci-imx6.c?h=v7.3)
- [google/gasket-driver](https://github.com/google/gasket-driver)
