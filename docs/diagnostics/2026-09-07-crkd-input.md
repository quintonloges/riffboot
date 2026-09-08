# CRKD Les Paul: kernel and Android input audit

Status: **investigation closed; automatic game mapping deferred and non-blocking
for the current appliance milestone**. Manual Clone Hero mapping is accepted.
The kernel/xpad path and Android keylayout function correctly; this is not a
current RiffBoot input or flashing defect. The
[returned button report](2026-09-07-crkd-button-report.md)
confirms all five fret events reach Android and identifies the guitar as
`1430:4748` (X-plorer) in PC / mode 8. The Generic.kl discussion below applies to
the initially proposed CRKD IDs; the observed identity uses AOSP's existing
X-plorer layout. The user's later manual Green binding records Button 1 and
selects Guest. No physical button test was performed by the build agent. See the
[closed plan](../exec-plans/completed/0002-crkd-controller.md) and
[future compatibility-mode backlog](../BACKLOG.md#clone-hero-guitar-compatibility-mode).
The initial audit and test procedure below are preserved as historical evidence;
they are not instructions to continue this investigation now.

## Initial observation and limits

At the start of the investigation, the user reported Pi 5 Android boot and native
Android Clone Hero installation. CRKD Les Paul, **PC platform / mode dial 8**:
Start and strum worked, but Green did not select Guest. These settings stayed fixed.

The proposed missing-xpad-support root cause is contradicted by the source and
binary below. At that point the remaining failure could occur before Android
delivered the button event or in the game's controller binding. No captured
guitar identity, raw reports or Android button events yet distinguished those
cases. The
existing successful CMA export includes keyboard/mouse input and xpad driver
registration, but no connected guitar.

## Exact kernel integration

| Item | Verified value |
| --- | --- |
| AOSP prebuilt project | `device/brcm/rpi5-kernel` |
| Prebuilt commit | `b4e473382893b179d5477f5d3eac22dc5c8470a1` |
| Kernel release | `6.18.26-gd03813ae6d7f-v8` |
| Matching source commit | `d03813ae6d7f783c72dc0edb248a51abaefc7c77` |
| Kernel configuration | `arch/arm64/configs/android_rpi5_defconfig` |
| Source build target | Kleaf `//common:rpi5`, selecting that defconfig |
| xpad | `CONFIG_JOYSTICK_XPAD=y`, built in |
| USB/input dependencies | `INPUT`, `INPUT_EVDEV`, `INPUT_JOYSTICK`, `USB`, `USB_XHCI_HCD`, `USB_XHCI_PCI`, `USB_XHCI_PLATFORM` all `y` |
| Existing keyboard/HID controls | `INPUT_KEYBOARD`, `KEYBOARD_GPIO`, `HID`, `HID_GENERIC`, `USB_HID` all `y` |
| Image SHA-256 | `15e8ca7959467b23b02fcf7ebb36bde3f1e47882341f4c37463a2ff0bef6d73c` |

The defconfig exactly matches the configuration extracted from the prebuilt's
`IKCFG_ST` section. xpad force feedback and player LEDs are disabled; neither is
needed for button or axis reporting. No `xpad.ko`, module signature change or
autoload service is needed because the driver is in Image. The returned CMA boot
log has `usbcore: registered new interface driver xpad`.

Android's pinned `device/brcm/rpi5/device.mk` copies this Image to the product's
`kernel` target. `device/brcm/rpi5/mkbootimg.mk` copies it, the DTBs and overlays
into `rpiboot` and then a 128 MiB FAT `boot.img`; `rpi5-mkimg.sh` assembles disk
partitions. Linux is built upstream separately, not during AOSP `m`.

The [source BUILD.bazel](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f783c72dc0edb248a51abaefc7c77/BUILD.bazel)
selects the [Pi 5 defconfig](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f783c72dc0edb248a51abaefc7c77/arch/arm64/configs/android_rpi5_defconfig)
and builds Image, modules and DTBs. The exact source/config/Image hashes are
tracked in [manifest/kernel.json](../../manifest/kernel.json), without vendoring
a generated Linux or AOSP tree.

## Requested upstream patch

[Commit 806ec7b797adc1cc9b11535307638a55ddfb873c](https://github.com/torvalds/linux/commit/806ec7b797adc1cc9b11535307638a55ddfb873c)
adds three ordinary Xbox 360 entries with `mapping=0`:

* `0351:1000` CRKD LP Blueberry Burst Pro Edition (Xbox).
* `0351:2000` CRKD LP Black Tribal Edition (Xbox).
* `3651:1000` CRKD SG.

It also adds `XPAD_XBOX360_VENDOR(0x0351)` and
`XPAD_XBOX360_VENDOR(0x3651)`. Each macro matches vendor-specific class `ff`,
subclass `5d`, protocol `01` (wired) and `81` (wireless). Both interface records
for each vendor are present in the ARM64 binary, as are all three device names.

All five source additions already exist in the
[matching xpad.c](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f783c72dc0edb248a51abaefc7c77/drivers/input/joystick/xpad.c).
`git apply --reverse --check` of the actual upstream patch against an isolated
copy of this driver succeeds. Therefore the patch was **neither reapplied nor
backported in RiffBoot**. It is already included in the pinned upstream base.

No kernel source/configuration, device-tree, CMA, firmware, clock, governor,
controller mode, launcher policy or Clone Hero code was changed.

## Android input path

The Pi product installs its upstream `vendor/usr/keylayout/Generic.kl`. No
CRKD-specific VID/PID or device-name layout exists. AOSP's `KeyMap` lookup falls
back to Generic after device-specific candidates. The installed Pi layout has
the following ordinary xpad mappings; it differs from AOSP Generic by unrelated
CEC keys.

| Linux input code | Android event |
| --- | --- |
| `BTN_A` / 304 | `BUTTON_A` |
| `BTN_B` / 305 | `BUTTON_B` |
| `BTN_X` / 307 | `BUTTON_X` |
| `BTN_Y` / 308 | `BUTTON_Y` |
| `BTN_TL` / 310, `BTN_TR` / 311 | `BUTTON_L1`, `BUTTON_R1` |
| `BTN_SELECT` / 314, `BTN_START` / 315 | `BUTTON_SELECT`, `BUTTON_START` |
| `BTN_MODE` / 316 | `BUTTON_MODE` |
| `BTN_THUMBL` / 317, `BTN_THUMBR` / 318 | `BUTTON_THUMBL`, `BUTTON_THUMBR` |
| `ABS_HAT0X`, `ABS_HAT0Y` | `HAT_X`, `HAT_Y` |
| `ABS_X`, `ABS_Y`, `ABS_Z`, `ABS_RX`, `ABS_RY`, `ABS_RZ` | `X`, `Y`, `Z`, `RX`, `RY`, `RZ` |

For conventional XInput guitar assignments, Green/Red/Yellow/Blue/Orange use
A/B/Y/X/LB and strum uses the vertical hat. That physical assignment still needs
observation on this guitar; the upstream CRKD patch itself adds no button or
axis remapping. xpad exposes sticks/triggers, not a separate accelerometer
sensor. Whammy/tilt can be received if the guitar reports them on those axes.

AOSP's Xbox/X-plorer layouts use the same button mappings but different names
for trigger/right-stick axes (`LTRIGGER`/`RTRIGGER` and `Z`/`RZ`). That could matter
to an application's axis expectations, but it cannot explain a missing Green
key. Preserve Generic until an actual event trace establishes a required
device-specific layout. Do not remap Generic globally.

`ueventd` creates `/dev/input/*` for the input group; inputflinger/system_server
have the normal SELinux access. Applications receive Android events without
direct access to evdev. No permission or access-control change is indicated.

## Regression protection and build

`scripts/check-controller-support.py` checks the prebuilt pin and hash, ARM64
header, embedded configuration, CRKD names, compiled CRKD and Microsoft USB
interface matches, and Pi keylayout. With `--boot-image`, it extracts Image from
the actual FAT partition and verifies it matches the checked kernel. RiffBoot
products require `cma=320M@0-1G`. `--source-dir` additionally verifies the matching
source/config/build files and CRKD entries. Ordinary checks are offline.

`build.sh` checks inputs and the generated boot partition; `release.sh` repeats
the boot check before compression. A new explicit `--repack-boot` workflow
executes the existing upstream recipe in fresh staging using an existing
matching ramdisk, compares every FAT payload, and records checksums/provenance.
It does not compile Linux, rebuild unrelated AOSP components or create a disk
image. See [BUILD.md](../BUILD.md#kernel-and-controller-verification).

Completed host verification on 2026-09-07:

* `./scripts/test.sh`: **86 Python tests passed**, including 14 controller checks;
  shell syntax/ShellCheck, manifest validation and launcher policy/provider tests
  passed. The full host run executed **59 song assertions**, including actual
  loopback transfers. An earlier sandbox run explicitly skipped socket tests;
  the later full run is the final evidence.
* `./scripts/build-apps.sh`: all three project APKs compiled against Android 17,
  generated DEX, aligned and passed APK signature verification. The checker
  requires no platform privileges. Android lifecycle and physical input remain
  untested here.
* The actual source/config/build subset, prebuilt Image and newly built FAT boot
  Image all pass `check-controller-support.py`. The vendor image's extracted
  Generic.kl is byte-identical to the reviewed source layout.
* The exact upstream patch passes reverse-application checking, confirming all
  five changes were already present. No Linux compilation/backport was performed.
* `build.sh --diagnostics --allow-dirty --repack-boot ... --ramdisk-sha256 ...`
  completed the upstream boot recipe and read-only FAT verification. Every one
  of **386 boot payloads** also matches the tested CMA image, including command
  line, kernel, ramdisk, DTBs and overlays. Only FAT metadata may differ. The
  ramdisk SHA-256 is
  `5455fac44d51d0fb1dea031ca57f43a6d65c679e71122ef4007df2997bc3414d`, independently
  matched to the ramdisk extracted from the preserved working CMA disk image.
* Artifact `SHA256SUMS` and repository `git diff --check` passed. The AOSP
  workspace remains at its pinned, clean upstream revisions; RiffBoot's changes
  are uncommitted development inputs, explicitly recorded in provenance.
  `build.sh --check --no-image --allow-dirty` also passed for the default
  `riffboot_rpi5-cp2a-user` product.

New artifacts (paths relative to repository root):

| Artifact | SHA-256 |
| --- | --- |
| `out/crkd-boot-20260907/boot.img` | `cf27fdd89c208fd900c107fbb4b1e798478a5721606749da6994534fb8537438` |
| `out/crkd-boot-20260907/Image` | `15e8ca7959467b23b02fcf7ebb36bde3f1e47882341f4c37463a2ff0bef6d73c` |
| `out/apps/RiffBootControllerCheck-dev.apk` | `210987d2c5069b0356fb6e655be26fa38958c9c264d270adb3f01b59b4bdb0dc` |

The boot artifact is a **FAT partition, not a whole-disk flash image**, and it
contains the same kernel/input behavior as the working image. It is a verified
baseline, not a claimed repair for Green. Keep the installed game and songs;
the subsequent physical observation and manual workaround are recorded in the
[button report](2026-09-07-crkd-button-report.md). No further build, flash or
controller diagnostic is required for this closeout.

Evidence logs are under `.work/logs/crkd-{boot-build,app-build,tests-full,
controller-verification,boot-payload-comparison}-20260907.*`. The boot directory
also contains `boot-info.json`, the resolved source manifest and `SHA256SUMS`.

Changed files are `manifest/kernel.json`, `scripts/check-controller-support.py`,
`scripts/rebuild-boot.py`, `scripts/build.sh`, `scripts/release.sh`,
`scripts/lib/common.sh`, `scripts/build-apps.py`, `tests/test_controller_support.py`,
`tests/test_build_workflow.py`, all five files under `apps/controller-check/`,
`patches/README.md`, `docs/ARCHITECTURE.md`, `docs/BUILD.md`,
`docs/COMPATIBILITY.md`, this report and the two execution plans that were active
during the audit. The controller investigation is now archived under `completed/`.

## Physical check

Historical procedure: the user already returned the report and confirmed manual
Green rebinding. No repeat run is requested for this deferred issue.

Use the working image and installed Clone Hero; a duplicate kernel patch does
not require reflashing. The optional `RiffBootControllerCheck-dev.apk` is a
project-owned diagnostic app, not a game binary and not a replacement HOME.

1. Copy `out/apps/RiffBootControllerCheck-dev.apk` to USB. On the Pi, open it in
   Files, accept the ordinary install prompt and open **RiffBoot Controller Check**.
2. Keep **PC / mode 8**. Click **Begin input test** with the mouse or keyboard.
   Press/release Green, Red, Yellow, Blue and Orange in that order, then strum
   up/down, Start, Back, D-pad, whammy and tilt. A keyboard Escape/Back or the
   on-screen Stop/Close buttons provide an exit; no input is captured in the
   background.
3. Click **Stop**, then **Save report** and choose the USB drive. Return the
   `riffboot-controller-report.txt` with whether the guitar used cable or receiver.

A Green press observed as scan code 304 / `KEYCODE_BUTTON_A` establishes that
the button reaches this ordinary Android app. The original decision path was to
inspect the game's controller binding if Clone Hero still ignored it. An unknown
key or a different scan code would direct a minimal keylayout investigation. No Green
event in the checker alone does not identify the lower-layer fault; raw
evdev/USB evidence could then be necessary. The returned evidence has resolved
this investigation to the accepted game-mapping workaround. Do not claim full
hardware validation until Guest selection, all frets, strum, axes, reconnect,
existing keyboard/gamepad
controls and normal game exit/launcher recovery have actually passed.
