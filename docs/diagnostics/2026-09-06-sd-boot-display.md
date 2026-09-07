# Compatibility SD boot/display investigation

Recorded 2026-09-06 UTC. **User-reported Pi 5 test failed: no HDMI output.**
The [subsequent failed-card capture](2026-09-06-surfaceflinger-drm.md) proves
Linux/Android native startup followed by repeated SurfaceFlinger/Mesa failure.
The later [controlled CMA test](2026-09-06-cma-boot-success.md) restored graphics
and booted Android with unchanged EEPROM. This report preserves the original
failure investigation. All 386 expected files on
the failed card's boot partition match the original image byte-for-byte by
SHA-256. There is no observed boot-file discrepancy to fix.

The user subsequently confirmed that UART hardware is unavailable. The
[non-UART diagnostics](NON-UART.md) and controlled CMA test have now completed.
The serial procedure below is retained as an alternative for future diagnosis.

## Hardware observation and scope

The user observed irregular SD activity LED flashes, no repeating bootloader
error code and absolutely no HDMI output. The same Pi 5, power supply, HDMI
cable, display input and HDMI port boot an existing LibreELEC SD card. This
controls several hardware variables, but uses different storage and software;
it does not establish whether Android firmware loading, Linux or userspace ran.

The subsequent no-media HDMI diagnostics test produced this user-reported text:

```text
Raspberry Pi 5 - 16GB
bootloader: 26826259 2024/09/23
display: DISP0: HDMI HPD=1 EDID=ok #2 DISP1: HPD=0 EDID=none #0
```

This establishes that the EEPROM bootloader displays its diagnostic page and
detects/reads EDID on DISP0. DISP1 being disconnected is expected with a single
HDMI cable. The result applies to the no-media test; it does not establish that
the Android SD was read, the kernel started or Linux KMS worked.

No Pi is attached to the builder. Board revision, complete EEPROM configuration
and boot order, display model/mode, elapsed Android observation time and Android
boot runtime logs are not yet recorded.
Clone Hero installation and the game compatibility gate have not been reached.

The user authorized inspection and explicitly prohibited card changes. The
host reports `/mnt/d` as Windows `D:` through a `9p`/drvfs mount with `ro` in its
options. Windows reports the physical disk's `IsReadOnly` as false: the WSL mount
is read-only, not a hardware write-protect guarantee. All investigation commands
used read-only access. We performed no remount, filesystem repair, configuration
edit, flash, EEPROM write or upstream change. These reads do not establish
whole-card byte identity or exclude background writes by Windows.

## Firmware/device-tree compatibility lead

The reported bootloader date predates a relevant firmware correction. Raspberry
Pi's [2025-02-11 release notes](https://github.com/raspberrypi/rpi-eeprom/blob/6609691dc45f92bc0a8bbd1ac92dd0c0ff54ab5c/firmware-2712/release-notes.md#2025-02-11-cm5-no-wifi-stability-improvements-latest)
describe a fix for inconsistent handling of device trees with root
`#size-cells = <2>`. Both Pi 5 DTBs on the actual failed card use that format:

| Read-only check | Result |
| --- | --- |
| `bcm2712-rpi-5-b.dtb` root address/size cells | 2 / 2 |
| `bcm2712d0-rpi-5-b.dtb` root address/size cells | 2 / 2 |
| Each DTB against original image and pinned prebuilt | Exact byte match |
| Kernel physical address width | 48 bits, with 64-bit physical addresses and sparse memory |

This is a concrete firmware/DTB compatibility lead, not evidence that this Pi
cannot support 16 GB. The kernel configuration has no apparent 8 GB addressing
limit. Upstream's January 2025 16 GB refresh-timing changes are not documented
as a prerequisite for basic boot. Both generic and D0 Pi 5 DTBs are shipped;
the firmware-selected and modified live tree has not been captured.
An [upstream user report](https://github.com/raspberrypi/rpi-eeprom/issues/652)
also records Ubuntu running on a 16 GB Pi with the exact September 2024 EEPROM
version before encountering a separate update problem. Bootloader age alone
does not make this board universally unbootable.

There is related display evidence from another project using the Raspberry Pi
6.18 kernel. [Home Assistant OS 18.0](https://github.com/home-assistant/operating-system/releases/tag/18.0)
documented early loss of Pi 5 display output with firmware older than 2025-02-12.
[Version 18.1](https://github.com/home-assistant/operating-system/releases/tag/18.1)
reports resolving that failure and includes a kernel update to 6.18.34. This is
corroboration from a different OS, not an Android reproduction. Our pinned kernel
is 6.18.26. `CONFIG_FB_SIMPLE=y` and `CONFIG_DRM_VC4=y` are enabled;
`CONFIG_DRM_SIMPLEDRM` and `CONFIG_VT` are disabled. A fix to a firmware
framebuffer alone would not establish whether Android's later VC4/KMS display
path works. No specific kernel patch has yet been shown to fix this image.

The [HAOS update's firmware pin](https://github.com/home-assistant/operating-system/pull/4814)
is `raspberrypi/firmware@89752d47a688ec33c9f0c38f6549f627e5c143f9`.
Both Pi 5 DTBs from that pin decode identically to ours except for
`/reserved-memory/linux,cma/size`: one cell there, two cells here. Root and
reserved-memory cell declarations remain 2/2. However, our enabled
`dtoverlay=cma,cma-320` replaces that property with a one-cell size through
`size:0`. Consequently the base-DTB difference alone does not describe the live
boot configuration or identify the failure. Do not prescribe a CMA patch from
this comparison. The live firmware-modified tree remains the missing evidence.

Keep firmware/DTB compatibility as a candidate while obtaining the failed-card
capture and any Android runtime evidence. A later controlled firmware test
would need the existing EEPROM configuration/boot order recorded and preserved,
and the original failed card protected from further Android writes. Do not
replace a DTB, cap RAM, change HDMI timings or update EEPROM on the basis of
bootloader age alone. The original image remains the reference; the appliance
and Clone Hero gates remain on hold.

## Image and source identity

The original artifact is
`out/riffboot-compatibility-rpi5-0.1.0-dev.img.xz`, SHA-256:

```text
fc255fec009b542ec4d2e485cf9178261aa4e535f1c3db9c540c61049f1ffc99
```

Its preserved raw image is
`.work/aosp/out/target/product/rpi5/RaspberryVanillaAOSP17-20260905-rpi5.img`
(15,360,000,000 bytes), with the previously verified SHA-256:

```text
483a97b0db50223aefac500d425d708fe57970df1ca8d1d4d678420a67d2111d
```

This is the stock SD `aosp_rpi5-cp2a-userdebug` product, AOSP
`android-17.0.0_r1` / `CP2A.260605.016`. It contains no RiffBoot apps or Clone Hero.
The Pi 5 device checkout is clean at
`25a7ccffe9d769039906859f5641967e1aaa7564`; its kernel checkout is clean at
`b4e473382893b179d5477f5d3eac22dc5c8470a1`. All pins remain in
[`manifest/pins.json`](../../manifest/pins.json).

## Card against original image

The FAT payload was extracted afresh from the raw image at byte offset
1,048,576 with `mcopy`; this comparison did not rely solely on build staging.
All 386 expected paths are present and have identical sizes and SHA-256 hashes.
The two extra files are `System Volume Information/IndexerVolumeGuid` and
`System Volume Information/WPSettings.dat`. No extra boot configuration or
runtime log file was found in this mounted partition.

Selected matching hashes:

| Path | Bytes | SHA-256, identical on card and in image |
| --- | ---: | --- |
| `config.txt` | 512 | `9adc37cc42f7f27b4b1335fca8138b8dfeb927c3dad56d45bd62e66233ef5a84` |
| `cmdline.txt` | 118 | `ba90a62f38e8840df2c4345b687aa2afe557b830bad601792701a44257f2c8db` |
| `Image` | 52,947,456 | `15e8ca7959467b23b02fcf7ebb36bde3f1e47882341f4c37463a2ff0bef6d73c` |
| `ramdisk.img` | 1,595,576 | `5455fac44d51d0fb1dea031ca57f43a6d65c679e71122ef4007df2997bc3414d` |
| `bcm2712-rpi-5-b.dtb` | 78,679 | `652bb30ba94f47f17dc2e4ac5d1f63ddd72a21d3304a44be55c0caaf8e24de96` |
| `bcm2712d0-rpi-5-b.dtb` | 78,683 | `4ed5a973bd4517b6382d23cacfcdf322fa9cfe65278cbe2575bb4b85f7679282` |
| `overlays/overlay_map.dtb` | 5,971 | `18a5fac97ef3dfbd2b3fb00b622e60772a126cbf8789a8fe53cd69b61db6547f` |
| `overlays/vc4-kms-v3d-pi5.dtbo` | 3,306 | `10aed8569c51aeeffa7a09c51a45de8dd56c12d6b72f2b93e7f8d19594818e2d` |

The config matches `device/brcm/rpi5/boot/config.txt`; the kernel, DTBs and
entire overlay directory match `device/brcm/rpi5-kernel`; ramdisk and command
line match the generated product outputs. Both text files use LF, have their
final newline, and contain no BOM, CR or NUL. The command line is one line.

Read-only Windows `Get-Partition`, `Get-Disk` and `Get-Volume` queries identify a
31,914,983,424-byte MBR card through a USB reader, with 512-byte sectors and a
FAT32 volume labelled `boot`. Reported geometry matches the generated image:

| Linux/image partition role | Offset, bytes | Size, bytes |
| --- | ---: | ---: |
| p1 boot, active FAT32 LBA | 1,048,576 | 134,217,728 |
| p2 extended container | 135,266,304 | 3,644,850,176 |
| p5 system | 136,314,880 | 3,221,225,472 |
| p6 vendor | 3,358,588,928 | 402,653,184 |
| p7 metadata | 3,762,290,688 | 16,777,216 |
| p3 userdata | 3,780,116,480 | 11,579,883,520 |

Windows assigns different partition numbers to this extended layout; the table
uses the image/Linux numbering and compares offsets/sizes. The reader's USB bus
does not make this an Android USB-boot image: its fstab targets SD devices.

During this initial inspection Windows denied an explicit `FileAccess.Read`
open of `PhysicalDrive1`, preventing raw-sector and Android-partition checks.
The user later completed an administrator-operated read-only capture. The
[follow-up analysis](2026-09-06-surfaceflinger-drm.md) validates its layout and
boot/system/vendor contents and reviews the actual Android crash evidence.
Windows' `Healthy` label alone is not an ext4 check.

## Boot path against upstream expectations

The pinned [image makefile](https://github.com/raspberry-vanilla/android_device_brcm_rpi5/blob/25a7ccffe9d769039906859f5641967e1aaa7564/mkbootimg.mk)
copies `boot/*`, the prebuilt `Image`, `bcm2712*-rpi-*.dtb`, all overlays and the
generated ramdisk into a 128 MiB FAT32 filesystem. The card follows that layout.

Active settings from `config.txt` include:

```ini
kernel=Image
initramfs ramdisk.img followkernel
camera_auto_detect=1
disable_overscan=1
dtoverlay=vc4-kms-v3d
dtoverlay=cma,cma-320
dtoverlay=dwc2,dr_mode=peripheral
```

The file ends with the upstream `[cm5]` USB-OTG conditional and `[all]`; display
panel overlays remain commented out. No custom HDMI mode is set.

The explicit `kernel=Image` selects the filename used here. Pi 5 firmware lives
in its bootloader EEPROM, so missing `start*.elf`, `fixup*.dat` and
`bootcode.bin` are expected. Pi 5 boots only in 64-bit mode; an explicit
`arm_64bit=1` is not required. These are documented Pi 5 rules, not changes to
apply to this card. See [firmware/kernel configuration](https://www.raspberrypi.com/documentation/computers/config_txt.html#kernel)
and [bootloader documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html).

Five DTB-to-DTS conversions passed using the AOSP prebuilt `dtc`: both Pi 5 board
DTBs, `overlay_map.dtb`, `vc4-kms-v3d-pi5.dtbo` and `cma.dtbo`. The map contains:

```dts
vc4-kms-v3d {
    bcm2835;
    bcm2711 = "vc4-kms-v3d-pi4";
    bcm2712 = "vc4-kms-v3d-pi5";
};
```

Thus the generic overlay name is the upstream route to the Pi 5 overlay. Both
Pi 5 base DTBs identify `raspberrypi,5-model-b` / `brcm,bcm2712`. This validates
the shipped artifacts; the firmware's actual DTB selection and applied tree
still require runtime evidence.

The kernel has a valid ARM64 image header and release
`6.18.26-gd03813ae6d7f-v8`. Gzip integrity/decompression of the ramdisk passed;
its CPIO lists first-stage `init`, device nodes, mount directories and
`fstab.rpi5`. That fstab matches upstream: first-stage system on `mmcblk0p5`,
vendor on `p6`, metadata on `p7`, and later userdata on `p3`. An Android
initramfs uses these entries; absence of a Linux distribution's `root=` argument
does not by itself indicate a missing root filesystem setting.

The image-derived kernel config has these built in (`=y`): initramfs/gzip,
MMC block/SDHCI/BRCMSTB, ext4, PL011 console/earlycon, DRM/KMS, VC4 and V3D.
These boot paths do not depend on finding those drivers as ramdisk modules.

## What the black display can and cannot show

The card's exact command line is:

```text
console=ttyAMA10,115200 androidboot.hardware=rpi5 androidboot.verifiedbootstate=orange androidboot.selinux=permissive
```

`CONFIG_VT`, `CONFIG_LOGO` and `CONFIG_DRM_SIMPLEDRM` are disabled. There is no
Linux virtual terminal or kernel logo for HDMI boot text, even though native
VC4/V3D graphics support is built in. Simply appending `console=tty0` would not
enable a virtual terminal in this kernel.

Stock Android's boot animation runs later, after filesystem mounts and graphics
services. The pinned `frameworks/base/cmds/bootanimation/BootAnimation.cpp`
includes the stock-logo fallback, and SurfaceFlinger controls animation startup.
The device's `vendor.hwc.drm.force_mode=1920x1080` is an Android composer property,
not a firmware or early-console setting. No `video=` override is present; KMS
mode discovery uses the connector/display information. See the
[display configuration documentation](https://www.raspberrypi.com/documentation/computers/configuration.html#configure-display-settings).

**Inference:** a black screen cannot distinguish firmware loading failure from
kernel, storage/first-stage init, DRM/connector or Android graphics failure.
The reported irregular LED activity is not a decoded error or proof that any
particular stage succeeded. There is no basis yet for forced HDMI timings,
clock changes, replacing the graphics overlay or downgrading Android.

## UART alternative: existing console, no config edit

The decoded DTBs map `serial10` to the enabled PL011 at
`/soc@107c000000/serial@7d001000`, with `stdout-path = "serial10:115200n8"`.
Together with the built-in driver and current `console=` argument, this is a
configured Linux console path. Raspberry Pi maps `ttyAMA10` to the Pi 5's
dedicated three-pin connector labelled **UART** and documents the PL011 UART10
default as enabled. See [UART configuration](https://www.raspberrypi.com/documentation/computers/configuration.html#primary-and-secondary-uarts).

If UART hardware becomes available, this remains an alternative to the current
[non-UART diagnostic image](NON-UART.md):

1. With Pi power disconnected, connect a Raspberry Pi Debug Probe's UART port
   to the Pi 5 **UART** connector using its keyed cable. Use 3.3 V UART signaling;
   a 5 V or RS-232 adapter is unsuitable. The existing `ttyAMA10` configuration
   targets this dedicated port. See the [Debug Probe guide](https://www.raspberrypi.com/documentation/microcontrollers/debug-probe.html).
2. On the capture computer, open the probe's serial device at **115200 baud,
   8 data bits, no parity, 1 stop bit, no flow control**, and enable file logging
   before powering on the Pi. On Windows use the probe's COM port in a serial
   terminal; on Linux the commands below capture bytes without sending input.
3. Boot with the existing boot configuration and the same HDMI chain. Capture for at least
   two minutes, longer if output continues; record duration and preserve the
   complete log, including any repeated restarts or panic. This is an observation
   interval, not a measured first-boot timeout. The test itself may write Android
   metadata/userdata normally; it does not require an edit to the boot partition.
   If the failed physical card must remain preserved without further writes,
   perform this boot test on a sector clone instead. This is a proposed future
   hardware test, beyond the inspection performed here.

Example for a Linux capture host with access to the probe's device:

```sh
ls -l /dev/serial/by-id/
serial_port=/dev/serial/by-id/REPLACE_WITH_PROBE_DEVICE
stty -F "$serial_port" raw 115200 cs8 -cstopb -parenb -crtscts -ixon -ixoff -echo clocal
cat "$serial_port" | tee rpi5-current-image-uart.log
```

Stop capture with Ctrl-C. A Windows COM device is not automatically a WSL serial
device; using a Windows terminal avoids needing USB forwarding into WSL.

The current card has no `earlycon` argument and no `uart_2ndstage=1`. EEPROM
`BOOT_UART` is unknown (documented default `0`). Consequently output may begin
only when the normal PL011 console registers. An empty log is inconclusive:
verify the capture connection before attributing silence to the kernel.
See [bootloader UART](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#boot_uart)
and [firmware logging](https://www.raspberrypi.com/documentation/computers/config_txt.html#uart_2ndstage).

If capture with the existing configuration is silent, a later agreed experiment on a copy
can add `earlycon=pl011,0x107d001000,115200n8` to the existing single command
line and `uart_2ndstage=1` to `config.txt`. The address is the
[documented Pi 5 debug UART address](https://www.raspberrypi.com/documentation/computers/configuration.html#enable-early-console-for-linux).
These settings have **not** been applied or hardware-tested. No EEPROM change
is required for the first capture. Review logs before selecting a display-only
experiment or asking for another image build.

## Preserved host evidence

Ignored `.work/boot-investigation-20260906/` contains the fresh `image-boot/`
extraction, `image-boot.sha256`, `boot-comparison.json`,
`image-layout-vs-windows.json`, five decoded `.dts` files and the decompressed
ramdisk CPIO/fstab. The boot-file hash manifest itself has SHA-256
`2be5b4a76ae6329eb67ea8db601439b1cc6014f57e0b3a850a60d2b4a8911f6b`.
The image-derived kernel config remains at
`.work/image-inspection/vintf-image/kernel/kernel_configs.txt`.

The subsequent `hdmi-16gb-firmware-audit.json` records the user-reported HDMI
diagnostics and fresh read-only DTB decodes/comparisons against both the card
and pinned inputs. The immutable EEPROM release-note snapshot is under
`upstream-research/rpi-eeprom-6609691dc45f92bc0a8bbd1ac92dd0c0ff54ab5c-release-notes.md`,
SHA-256 `62f6d445adbcaceeea6b916a5f3b5bd669b965f2158274e39ae4a74ab8b99f8c`.
The same directory contains `89752d4-*.dtb` and decoded `*.dtb.dts` from the
HAOS firmware pin for the bounded CMA comparison. These are research inputs,
not replacements in the AOSP workspace or boot image.

To repeat the file comparison with the preserved manifest from the repository
root (these commands only read the card):

```sh
findmnt --target /mnt/d --output SOURCE,TARGET,FSTYPE,OPTIONS
boot_hashes=$(realpath .work/boot-investigation-20260906/image-boot.sha256)
(cd /mnt/d && sha256sum --check "$boot_hashes")
diff -qr .work/boot-investigation-20260906/image-boot /mnt/d
```

The final command currently reports only the extra Windows metadata directory
and exits 1 for that difference. No new image was built and the original
artifact's checksums/provenance were preserved. Continue the
[active execution plan](../exec-plans/active/0001-first-appliance.md) with
[non-UART evidence](NON-UART.md) before the RiffBoot appliance build.
