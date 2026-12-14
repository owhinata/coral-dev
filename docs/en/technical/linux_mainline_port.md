# Porting Mainline Linux 7.3

This page records how mainline Linux 7.3 was brought up on the Coral Dev Board (first generation, i.MX 8MQ / Phanbell) with the on-board Edge TPU and Wi-Fi working.
The Mendel Linux 5.3 (Eagle) rootfs and U-Boot are kept as they are; only the kernel, DTB and modules are replaced.

## Results

| Item | Mendel (4.14.98-imx) | Mainline 7.3.0-imx-coral+ |
|---|---|---|
| Boot (eMMC rootfs, systemd, login) | OK | OK |
| Edge TPU (PCIe 1ac1:089a) | Gen2 x1, apex/gasket | Gen2 x1, apex/gasket (out-of-tree) |
| PyCoral classify_image.py (parrot.jpg) | Scarlet Macaw 0.75781, 2nd 3.37 ms | Scarlet Macaw 0.75781, 2nd 2.85 ms |
| mobilenet_v2, 1000 consecutive inferences | - | 3.15 ms each, 0 output mismatches, identical after two reboots |
| Wi-Fi (QCA6174) | Qualcomm proprietary driver | ath10k, associates, mdt/SSH reachable |
| USB OTG gadget (mdt) | OK | OK (super-speed, detected by mdt; patch required) |
| USB-A host | OK | OK (mouse, USB Accelerator at SuperSpeed; patch required) |
| CSI camera (OV5645) | Not checked | OK (30 fps at 1280x960 and 1920x1080, 15 fps at 2592x1944; patch required) |
| eMMC | HS400 | HS200 (HS400 tuning is intermittent, so pinned) |
| Reboot (`reboot`) | OK | OK (via WDOG, patch required) |
| GPU (GC7000) | OK | OK (etnaviv + Mesa, OpenGL ES 2.0; `kmscube` at 1920x1080 runs at 60 fps; patch required) |
| HDMI output | OK | OK (1920x1080 / 1280x720; 720x480 flickers; patch required) |
| VPU | OK | Not supported yet |

## Working Directory

Everything lives in `kernel/` in this repository. The source trees (`kernel/linux`, `kernel/gasket-driver`) and build output are ignored by git.

| File | Purpose |
|---|---|
| `kernel/docker/Dockerfile` | Cross-build environment (Ubuntu 24.04 + gcc-aarch64-linux-gnu); the ARM GNU 8.3 toolchain used for Mendel cannot build Linux 7.x |
| `kernel/coral.config` | Kconfig fragment merged on top of the arm64 defconfig |
| `kernel/build.sh` | Runs `config` / `kernel` / `gasket` / `install` inside the container |
| `kernel/deploy.sh` | Copies Image, DTBs and modules to the board without touching existing files |
| `kernel/uboot-boot.py` | Drives U-Boot over the serial console to boot the new kernel once and record the log |
| `kernel/boot/boot.cmd`, `kernel/install-bootscr.sh` | U-Boot script that makes mainline the default (with Mendel fallback) and its installer |
| `kernel/patches/` | Patches against mainline and gasket-driver |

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

`CONFIG_LOCALVERSION="-imx-coral"` is deliberate: Mendel's `/usr/bin/usb-gadget-start.sh` identifies the board by checking that `uname -r` contains `imx`.

### 2. Deploy

```bash
kernel/deploy.sh
```

Files are installed as `/boot/Image-<ver>`, `/boot/imx8mq-phanbell-<ver>.dtb` and `/lib/modules/<ver>/`.
The board's sudo password is read from the terminal (or from the `CORAL_SUDO_PASSWORD` environment variable). `/boot` has little free space, so the old kernel image is removed before the new one is written.
The `/boot/Image` symlink (Mendel kernel) and the Mendel DTBs are left in place.

### 3. Make 7.3 the default kernel

```bash
kernel/install-bootscr.sh
```

This compiles `kernel/boot/boot.cmd` with `mkimage` and replaces `/boot/boot.scr` (the original is kept as `/boot/boot.scr.mendel-orig`).
The new script boots mainline when `Image-7.3.0-imx-coral+` and its DTB can be loaded, and otherwise falls back to the original Mendel flow (DTB selection by baseboardid, overlays.txt, M4).
To go back to Mendel, copy `/boot/boot.scr.mendel-orig` over `/boot/boot.scr` or rename `Image-7.3.0-imx-coral+`.

The board boots from eMMC (`/` = mmcblk0p2, `/boot` = mmcblk0p1); the SD card (mmcblk1) is used for `/home` only.

### 4. One-shot manual boot (for testing)

```bash
kernel/uboot-boot.py --version 7.3.0-imx-coral+ --port /dev/ttyUSB0 --reboot --linger 60
```

The script interrupts U-Boot autoboot and runs the commands below. The Mendel U-Boot environment has a bad CRC and falls back to defaults, where `fdt_addr` is undefined, so addresses are given explicitly.
A mainline Image is about 51 MB and would overlap Mendel's DTB address 0x43000000, so the DTB goes to 0x48000000.

```
ext2load mmc 0:1 0x40480000 Image-7.3.0-imx-coral+
ext2load mmc 0:1 0x48000000 imx8mq-phanbell-7.3.0-imx-coral+.dtb
setenv bootargs console=ttymxc0,115200 earlycon=ec_imx6q,0x30860000,115200 root=PARTUUID=<rootfs> rootfstype=ext4 rw rootwait net.ifnames=0 sysrq_always_enabled panic=10
booti 0x40480000 - 0x48000000
```

## Findings

### Device Tree: no PCIe at all

Mainline `arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts` has no PCIe nodes, so neither the Edge TPU nor Wi-Fi is enabled.
The following was added based on the Google DT (`fsl-imx8mq-som.dtsi`) (`patches/0001`, `0002`, `0003`).

| Item | Google DT | Mainline implementation |
|---|---|---|
| Edge TPU (PCIe1 @33c00000) | `ext_osc = <1>`, `reset-gpio` gpio3 18, `vph-supply` LDO7 | `pcie_bus` clock is a 100 MHz `fixed-clock`; `reset-gpio`/`vph-supply` unchanged |
| Edge TPU power | `reg_apex` (gpio3 15, always-on, 500 ms) | Same as a `regulator-fixed` |
| Wi-Fi (PCIe0 @33800000) | `ext_osc = <0>`, `disable-gpio` gpio3 11 (WL_REG_ON), `reset-gpio` gpio3 10 | See "internal refclk" below; WL_REG_ON is a `regulator-fixed` used as `vpcie-supply` |

### Internal reference clock for the Wi-Fi PCIe port

With `ext_osc = 0` the Google driver runs the PHY from the internal CCM 100 MHz clock (GPR14 `REF_USE_PAD = 0`) and feeds the Wi-Fi module's REFCLK from the ANAMIX PLLOUT (SYS_PLL1 800 MHz / 8) on the GPIO1_IO00 pad.
Mainline `imx8mq_pcie_init_phy()` assumes an external oscillator and always sets `REF_USE_PAD`, leaving the PHY without a clock; the next register access stalls the AXI bus and the whole system hangs (the boot log stops right after iATU detection).

Fix (`patches/0003`):

- `pci-imx6.c`: read `fsl,refclk-pad-mode`, the same property the i.MX8MM/8MP PCIe PHY binding uses, and clear `REF_USE_PAD` for `IMX8_PCIE_REFCLK_PAD_UNUSED`. The default keeps the old behaviour.
- DTS: use the existing clock `IMX8MQ_CLK_MON_CLK2_OUT` as `pcie_bus`, with `assigned-clocks` selecting `IMX8MQ_CLK_MON_SEL` → `IMX8MQ_CLK_MON_SYS_PLL1_DIV` at 100 MHz, and add `MX8MQ_IOMUXC_GPIO1_IO00_ANAMIX_REF_CLK_32K` to the pinmux.

### ath10k board data and MAC address

- The linux-firmware `board-2.bin` has no entry for this module's subsystem ID (0000:0000). Falling back to the generic `board.bin` gives continuous `wmi command timeout` right after initialisation.
  Copying Mendel's Qualcomm board data `/lib/firmware/bdwlan30.bin` to `/lib/firmware/ath10k/QCA6174/hw3.0/board.bin` fixes it (the original is kept as `board.bin.mendel-orig`; Mendel itself does not use this file).
- ath10k uses the OTP MAC (`e8:e8:b7:…`), while the NetworkManager profile on the Mendel rootfs is bound to the Google-provisioned MAC (`7c:d9:5c:…`).
  A `wifi@0,0` node under the PCIe0 root port with `local-mac-address` makes the connection come up automatically (`patches/0005`, board-specific value).

### gasket / apex driver

Three changes are needed to build google/gasket-driver (as of 2024-04) as an out-of-tree module for Linux 7.3 (`patches/gasket-driver-linux-7.3.patch`).

| Change | Kernel |
|---|---|
| Drop `.llseek = no_llseek` | `no_llseek` removed in 6.12 |
| `MODULE_IMPORT_NS("DMA_BUF")` (string literal) | 6.13 |
| `zap_vma_ptes()` → `zap_special_vma_range()` | Renamed in 7.1 (same arguments) |

### USB OTG port (gadget for mdt)

Three problems stacked up (`patches/0004`, `0005`, `0007`).

1. **Board detection in Mendel's gadget script**: `usb-gadget-start.sh` checks that `uname -r` contains `imx`, hence `CONFIG_LOCALVERSION="-imx-coral"`.
2. **Type-C role**: the PTN5150 CC logic is strapped as DFP (host) and the mainline driver never writes the CONTROL register, so the PC ended up as the device and supplied no VBUS. The Google driver programs DRP and then UFP at start-up.
   `extcon-ptn5150.c` now programs the port mode from the `connector` child node's `power-role` (`sink` → UFP, `source` → DFP, `dual` → DRP), and the DTS carries `connector { power-role = "sink"; data-role = "device"; }`. dwc3 is pinned to `dr_mode = "peripheral"`.
3. **dwc3 USB3 PHY suspend**: even with the above, dwc3 received no events at all (GEVNTCOUNT = 0, link state SS.Disabled) and the host never saw a pull-up. Register comparison with Mendel showed only minor differences, but `snps,dis_u3_susphy_quirk` (keep GUSB3PIPECTL.SUSPHY clear) makes the connection work. `snps,dis_u2_susphy_quirk` alone does not.

### USB-A host port

On mainline, devices plugged into the USB-A port did not work (`patches/0008`).

- A USB 2.0 device (a low-speed mouse) was detected, but every port reset failed with `usb usb1-port1: unable to enumerate USB device`.
- A USB 3.0 device (the Coral USB Accelerator) never established a SuperSpeed link, and failed the same way after falling back to USB 2.0.

As on the OTG port, the cause was dwc3 letting the USB3 PHY suspend (GUSB3PIPECTL.SUSPHY). Adding `snps,dis_u3_susphy_quirk` to `&usb_dwc3_1` in the DTS makes both the mouse and the USB Accelerator (SuperSpeed) work. This was checked by rebooting with DTBs that each carried one candidate: `snps,dis_enblslpm_quirk` and `snps,dis_u2_susphy_quirk` alone did not help. With the former, GUSB2PHYCFG has the same value as on Mendel and the port still fails. The Mendel kernel works with SUSPHY set, so the dwc3 driver behaves differently between the two kernels.

The PHY driver of the Mendel kernel sets the SSC range to 4003 ppm; the mainline init for i.MX8MQ does not (default 4980 ppm). A kernel with that setting added was tried, but the USB Accelerator runs at SuperSpeed without it, so it is not part of the patch.

For part of the investigation the USB Accelerator was not detected under either kernel. The cause was the orientation of the USB-C plug: with the cable and USB Accelerator at hand, SuperSpeed signals pass in only one orientation. It reproduces on the Mendel kernel, so it is unrelated to the kernel.

### CSI camera (Coral Camera, OV5645)

The mainline DTS does not describe the camera, and `/dev/video*` only listed the VPU decoders (`patches/0009`).

- **DTS**: enabled `i2c2`, `mipi_csi1` (MIPI CSI-2 receiver) and `csi1` (CSI bridge), and added `ovti,ov5645` at 0x3c on `i2c2`. Pins and GPIOs come from the Google DT.
- **Kernel config**: `CONFIG_VIDEO_IMX8MQ_MIPI_CSI2` was disabled. `coral.config` now enables it as a module, together with `CONFIG_VIDEO_OV5645` and `CONFIG_VIDEO_IMX7_CSI`.
- **Polarity of the power pin**: GPIO3_IO8, which the Google DT calls `pwn-gpios`, powers the sensor when high. Left low, the sensor does not answer on I2C and the driver fails with `ov5645_write_reg: write reg error -6`. Driving the GPIOs by hand in all four combinations showed that 0x3c answers, with chip ID 0x5645, only when both GPIO3_IO8 and RESET (GPIO1_IO12) are high. The DTS uses `GPIO_ACTIVE_HIGH` for `enable-gpios` and `GPIO_ACTIVE_LOW` for `reset-gpios`.
- **Clock**: the oscillator on the camera module is described as a 24 MHz `fixed-clock`. The SoC provides no clock. The measured frame rate matches what the driver expects (30.0 fps), so 24 MHz is right.
- **Pixel clock**: by default `imx8mq.dtsi` runs the clock of the pixel output side of the MIPI CSI-2 receiver (`ui`, `CSI1_PHY_REF`) at 333 MHz. With that, about one boot in three delivers no frames at all. The board DTS lowers it to 100 MHz, the rate of the Google kernel (`patches/0021`). See "No frames on some boots" below.
- **CMA**: the default 32 MiB cannot hold the buffers at 2592x1944 (about 10 MiB per frame); allocation fails with `dma alloc of size 10080256 failed`. `reserved-memory` in the DTS raises it to 128 MiB.

The mainline drivers use the media controller, so set the format on every stage before capturing. This needs `v4l-utils`, and the user must be in the `video` group (`prepare-rootfs.sh` sets up both).

```bash
M=/dev/media0
F='UYVY8_1X16/1280x960'
media-ctl -d $M -V "'ov5645 1-003c':0 [fmt:$F field:none]"
media-ctl -d $M -V "'imx8mq-mipi-csi2 30a70000.csi':0 [fmt:$F field:none]"
media-ctl -d $M -V "'csi':0 [fmt:$F field:none]"
v4l2-ctl -d /dev/video0 --set-fmt-video=width=1280,height=960,pixelformat=UYVY
v4l2-ctl -d /dev/video0 --stream-mmap --stream-count=30 --stream-to=/tmp/cam.raw
```

| Resolution | Result |
|---|---|
| 1280x960 | 30.0 fps |
| 1920x1080 | 30.0 fps |
| 2592x1944 | 15.0 fps |

The driver has only these three modes; others such as 640x480 are rejected (`pipeline start failed with -32`). The output is UYVY. A loop that captures 1280x960 with OpenCV (`cv2.VideoCapture('/dev/video0', cv2.CAP_V4L2)`) and classifies on the built-in Edge TPU ran at 25.7 fps (3.2 ms of inference per frame).

**Read speed of the capture buffers**: with the mainline driver as is, the CPU reads a capture buffer about 15 times slower than ordinary memory. `kernel/patches/0020` fixes that. The behaviour below is without the patch.

Writing to a file with `v4l2-ctl --stream-to=<file>` loses frames in the 30 fps modes (13 to 14 out of 60). Neither the driver nor the sensor drops them; reading from the capture buffers is slow.

- Without a file, or writing to `/dev/null`, 600 consecutive frames arrive with no gap in the sequence numbers.
- Frames are lost the same way on tmpfs and on the SD card, so storage speed is not the cause.
- The loss starts once the buffers are used up. With the default 4 buffers, about one frame in 4.5 is lost from around frame 10; with 8 buffers it starts at frame 27; with 16 (`--stream-mmap=16`) none of 60 frames is lost.
- Copying one 1280x960 frame (2.46 MB) out of a capture buffer takes 18.8 ms (131 MB/s). Ordinary memory of the same size takes 1.2 ms (1980 MB/s).

The capture buffers are DMA memory, which arm64 maps into user space as non-cacheable (`MT_NORMAL_NC`). Reading from it is slow, and copy plus write takes longer than one frame period (33 ms), so the driver runs out of free buffers and skips frames. A single copy per frame keeps up with 30 fps (an OpenCV loop that takes raw frames runs at 30.0 fps), but reading the buffer repeatedly had to be avoided: the frame had to be copied to ordinary memory first and processed there.

`0020` turns these buffers into cached memory. videobuf2 already has the mechanism (non-coherent memory): it synchronises the CPU cache when a buffer is handed to the driver (`QBUF`) and when it comes back (`DQBUF`). It is only used when user space passes `V4L2_MEMORY_FLAG_NON_COHERENT` to `REQBUFS`, though, and neither GStreamer nor OpenCV does. The patch adds a per-queue flag to videobuf2 that makes it the default (`prefer_non_coherent_mem`) and sets it for the CSI bridge (`imx7-media-csi`).

| One 1280x960 frame | Without the patch | With the patch |
|---|---|---|
| Copy out of the buffer | 18.8 ms (131 MB/s) | 2.9 ms (860 MB/s) |
| GStreamer `videoconvert` (UYVY → I420) | 41 ms | 3.9 ms |
| 60 frames with `v4l2-ctl --stream-to` | 13 to 14 frames lost | none lost |

Cached buffers carry the risk of reading stale data if a synchronisation is missed. The following checks show that it takes place.

- Only the first 8 rows of the `mmap`ed buffers were read for every frame, and each row was compared byte for byte with the same row of all earlier frames, over 120 frames (4 buffers, 30 times each). With sensor noise, fresh data never matches. No row matched.
- As a control, passing `V4L2_BUF_FLAG_NO_CACHE_INVALIDATE` and `V4L2_BUF_FLAG_NO_CACHE_CLEAN` to `QBUF` to turn the synchronisation off made 250 to 391 of 960 rows match an earlier frame. So the check does detect stale data, and by default the synchronisation is done.
- The check reads just 8 rows because reading a whole frame (2.46 MB) pushes it out of the L2 cache (1 MB), which hides stale data even with the synchronisation off.

The path where the GPU imports the buffers (`io-mode=dmabuf` with `glupload`) does not go through the CPU cache and is not affected.

`imx7-media-csi` and `videobuf2-v4l2` are modules, so replacing these two and rebooting is enough to apply the change.

#### No frames on some boots

Before `patches/0021`, some boots delivered no frames from the camera at all. On such a boot the kernel prints `csi: wait last EOF timeout` every time a stream is stopped. Every capture in that boot fails, and a reboot may fix it.

- **Symptom**: on every frame the CSI bridge detected the error that says the next frame started before the transfer of the current one finished (`BIT_ADDR_CH_ERR_INT`), and kept running its recovery. The driver does not log this error, so nothing shows.
- **Data that arrives**: the capture buffers of a failing stream held valid pixel values, but each line was about 690 or about 970 pixels long instead of 1280. Pixels are lost within the lines, so the bridge never counts a full frame.
- **Ruled out**: the sensor registers, the error registers of the MIPI receiver and the configuration registers of the bridge were the same in working and failing boots. Changing `hs_settle` between 4 and 22 did not recover a failing boot.
- **Cause**: switching only the `ui` clock inside a failing boot gave frames every time at 100 MHz, while going back to 333 MHz worked or failed at random. In total 333 MHz failed 10 times out of 26 and 100 MHz worked 24 times out of 24. The outcome is fixed when the clock divider is programmed and stays until it is programmed again, which is why it differs between boots and never within one.

Why pixels are lost at 333 MHz (how the divider state matters) was not established. The OV5645 needs at most 84 Mpixel/s (2592x1944), so 100 MHz is enough. With `patches/0021`, 15 consecutive reboots all delivered frames, and all three resolutions run at the frame rates in the table.

### GPU and HDMI output

**HDMI**: on the i.MX 8M Quad, HDMI goes from the DCSS display controller through the Cadence MHDP8501 bridge to the HDMI connector. v7.3 has the DCSS driver but neither the MHDP8501 nor the HDMI PHY driver. We carry the [v23 series](https://lore.kernel.org/all/20260519-dcss-hdmi-upstreaming-v23-0-5615524a9c63@oss.nxp.com/) (May 2026) that NXP is upstreaming (`patches/0010`–`0016`; of its eight patches, the one for another board is left out).

- The device tree patch (`0016`) does not apply to v7.3 as posted, so it is re-applied by adding the `port` to the existing `dcss` node.
- v7.3 replaced the bridge `atomic_reset` hook with `atomic_create_state`, so the driver is adjusted in one place (`0017`).
- The board enables `dcss` and `mhdp` and adds an `hdmi-connector` (`0019`).
- The MHDP8501 firmware is part of the boot image (`u-boot.imx`) and is started by the boot ROM. The kernel does not load it (check with `/sys/kernel/debug/32c00000.bridge/firmware_version`).

**GPU supply**: etnaviv had always detected the GPU, but the board locked up on the first rendering (no kernel message, serial console dead). BUCK3, the GPU supply, had no consumer, so the regulator core switched it off as unused 30 s after boot (`buck3: disabling`). BUCK3 is now the `power-supply` of the GPU power domain `pgc_gpu` (`0019`), so it is on only while the GPU is in use.

**Monitor switched off**: a monitor that is switched off still signals a connection (HPD) but does not answer EDID requests. The text console would then be created with a fallback mode (720x480). The fbdev console cannot grow its framebuffer afterwards, so it stays at 720x480 after the monitor is switched on, and on this board 720x480 (27 MHz pixel clock) flickers. The driver therefore reports the monitor as connected only once the EDID can be read, and retries every two seconds (`0018`). As a side effect, displays that provide no EDID get no output.

**User space**: Mesa is required. `prepare-rootfs.sh` installs `libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube` and adds `mendel` to the `render` group. On an existing board run:

```bash
sudo apt-get install -y --no-install-recommends libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube
sudo usermod -aG render mendel
```

Use `kmscube` to check. HDMI is `card1` (`imx-dcss`) and the GPU is `card0` (`etnaviv`).

```bash
kmscube -D /dev/dri/card1              # spinning cube, Ctrl-C to quit
kmscube -D /dev/dri/card1 -v 1280x720  # pick a mode
```

`kmscube` quits as soon as its standard input is readable, so when it is run as a command over SSH keep the input open, for example `tail -f /dev/null | kmscube ...`.

Checked:

- Console at 1920x1080 60 Hz; `kmscube` at 60.0 fps (renderer `Vivante GC7000 rev 6214`, OpenGL ES 2.0)
- 1280x720 is fine, 720x480 flickers (also when the EDID was read correctly)
- Unplugging and replugging the cable, connecting a monitor after booting without one, and switching the monitor on after booting with it off all end up at 1920x1080

**Weston**: the Weston Wayland compositor (14.0.2 from Debian 13) works. It renders on the GPU (`Vivante GC7000`), and `weston-simple-egl` runs at 60 fps at 1920x1080. `prepare-rootfs.sh` installs `weston` and `seatd` and starts Weston at boot.

| File | Purpose |
|---|---|
| `/etc/systemd/system/weston.service` | Runs `weston --backend=drm` as `mendel`. The display and input devices come from seatd (`LIBSEAT_BACKEND=seatd`). The DRM card number is not fixed, so it is looked up from `/dev/dri/by-path/platform-32e00000.display-controller-card` |
| `/etc/xdg/weston/weston.ini` | `require-outputs=none`: keep running without a monitor and enable the output when one is connected. `idle-time=0`: never blank the screen. By default the output is turned off after 300 s without input; the monitor, left without a signal, then toggles hot-plug every few seconds and nothing is shown until a key or the mouse is used |
| `/etc/profile.d/weston.sh` | Sets `XDG_RUNTIME_DIR=/run/weston` and `WAYLAND_DISPLAY` in login shells |

No `XDG_RUNTIME_DIR` is created for SSH logins in this setup, so the service provides `/run/weston`. Starting Wayland applications over SSH:

```bash
weston-terminal &          # as is in a login shell (logged in with ssh)
# be explicit in non-login shells and scripts
XDG_RUNTIME_DIR=/run/weston WAYLAND_DISPLAY=wayland-1 weston-simple-egl
```

USB mouse and keyboard input work, and so does switching the monitor on after booting with it off.

On an existing board, run `apt-get install weston seatd`, create the three files above with the same contents as in `prepare-rootfs.sh`, and run `systemctl enable --now seatd weston`. To stop starting it at boot, run `sudo systemctl disable --now weston` (the text console comes back). While Weston runs it owns the display, so `kmscube` cannot be run directly.

**720x480 flicker (open)**: only 720x480 (27 MHz) flickers. The following were checked and ruled out.

| Checked | Result |
|---|---|
| How the pixel clock is made. 27 MHz equals the reference clock, so the SSCG PLL is bypassed and never locks | Still flickers with the PLL synthesising 27 MHz and locked |
| Video format code in the AVI InfoFrame. The monitor's EDID lists only VIC 3 (16:9); VIC 2 (4:3) was sent | Still flickers with VIC 3 |
| Sync polarity. 720x480 is the only tested mode with negative sync | Still flickers with positive sync in both DCSS and the bridge (no picture with positive sync in DCSS only) |
| HDMI PHY settings for 27 MHz | Same as the table in the NXP vendor kernel (lf-6.6.y) |
| DCSS timing setup, bridge mode setup | Same as the vendor kernel |

What is left is the analog configuration of the HDMI PHY at low TMDS rates, or how the monitor used here handles 720x480. No other display was tried. The driver fixes the colour depth at 8 bits, so the same mode cannot be tried at another TMDS rate (10 / 12 bit).

Not checked: ordinary GUI applications under Weston, HDMI audio, CEC, modes above 1920x1080, DisplayPort.

### Reboot hangs

Mainline stops right after `reboot: Restarting system` because PSCI SYSTEM_RESET never returns.
The Mendel kernel also uses PSCI, but there imx2-wdt is still running at shutdown (`Device shutdown: Expect reboot!`) and the WDOG resets the board one second later, which hides the problem.
The imx2-wdt restart handler priority was raised to 192, above PSCI (129), so the WDOG performs the reset (`patches/0006`).

### eMMC HS400

HS400 tuning succeeds or fails depending on the boot (`mmc_select_hs400 failed, error -84`); on failure the rootfs is never found and boot stalls in `rootwait`. `usdhc1` carries `no-mmc-hs400` to pin HS200.

## Open Issues

- VPU, HDMI audio
- HDMI 720x480 (27 MHz) output flickers
- The MHDP8501 / HDMI PHY drivers are patches under review upstream (v23); replace them once merged
- snvs RTC probe failure (-110)
- eMMC HS400
- Upstream-ready form of `fsl,refclk-pad-mode`, the PTN5150 port-mode setting and the WDOG priority change

## References

- Google kernel: [coral/linux-imx](https://coral.googlesource.com/linux-imx/) (`arch/arm64/boot/dts/freescale/fsl-imx8mq-som.dtsi`, `drivers/pci/dwc/pci-imx6.c`)
- Mainline: [imx8mq-phanbell.dts (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts?h=v7.3), [pci-imx6.c (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/drivers/pci/controller/dwc/pci-imx6.c?h=v7.3)
- [google/gasket-driver](https://github.com/google/gasket-driver)
