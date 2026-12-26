# Compatibility and release gate

## Current status: USB BOOT OBSERVED; AUDIO FAILURE AND SLOW STARTUP UNDER INVESTIGATION

On 2026-09-07 the user confirmed that the Android APK on the Pi 5 is a viable
target and the game plays through cleanly. **The basic game-viability gate is
passed.** The first USB appliance artifact is packaged and passes host-side
validation. The user now reports USB boot and game launch after a long startup,
followed by "Failed to initialize audio device". Investigate audio before
continuing gameplay acceptance; the observations and their limits are below.
The [gameplay record](diagnostics/2026-09-07-gameplay-success.md)
distinguishes this user-performed playthrough from measured performance and
remaining appliance tests. Manual game mapping is accepted; automatic guitar
mapping remains deferred.

### USB startup observation, 2026-10-24

The user reports that the USB installation believed to be the latest
`riffboot-rpi5-0.1.0-dev.img.xz` eventually reached the appliance after more than
15 minutes at the animated Android logo. They downloaded Clone Hero, connected
their controller and launched the game, initially displaying "Unpacking files"
and subsequently reporting the audio failure below. The exact flashed artifact/hash and installed game version
have not been confirmed. This establishes user-observed boot, download and game
startup; unpacking completion, gameplay on this installation and subsequent boot
times remain unverified.

The initial interpretation of a permanent boot failure was premature. The source
difference between the earlier `userdebug` image and the current `user` build's
SELinux enforcement remains an unconfirmed lead, not an established cause of
this delay. No runtime logs or performance measurements from this USB boot have
been captured. The packaged image uses `pm.dexopt.first-boot=verify`, the standard
first-boot setting, and places both Android and userdata on the USB boot disk.

Record the USB drive model/type, port/hub connection, and subsequent boot and
game-launch durations after diagnosing the audio failure. Poor storage
performance, first-run work, throttling and service retries require evidence;
do not infer a cause or change clocks, firmware, security policy or images from
elapsed time alone. The controller connection does not establish gameplay input
coverage or automatic mapping. Full appliance acceptance remains open.

### Audio initialization failure, 2026-10-24

Clone Hero now reports **"Failed to initialize audio device"**. The user confirms
HDMI audio with the cable in the Pi socket nearest USB-C power (HDMI0), matching
the packaged `persist.vendor.audio.device=hdmi0` default. Following the requested
Android notification/alarm preview check, the user reports no sounds from the
Pi. This points to a system-level audio problem rather than a game-only failure,
but does not by itself distinguish mute, routing or service initialization.
No runtime capture from this USB installation is available.

Host inspection identifies a specific policy/driver compatibility lead:

* The earlier working CMA SD capture's
  `out/riffboot-diagnostics-cma320/after-30-seconds/logcat.txt` contains
  `permissive=1` denials for `hal_audio_default` and `audioserver` accessing
  `/memfd:MessageQueue`, labelled `u:object_r:tmpfs:s0`. Audio continued in that
  permissive boot; these are historical logs, not logs from the current failure.
* The local USB image's compiled policy has no allow rule granting either audio
  domain `read`, `write` or `map` access to `tmpfs:file`, and has no permissive
  domains. Its vendor partition matches the recorded artifact hash
  `c188377f6ac7230ec755457e83183e3c4cd7d99730e66c24040c32127600553c`.
  The policy extracted read-only from `vendor.img` matches the staged policy,
  SHA-256 `fa7855dc2a518cf9f07b9b2b9bf74756eeb06a35c76e1627930c2e94a63d0bfc`.
* In the pinned source, `system/libfmq/include/fmq/MessageQueueBase.h` maps
  `MessageQueue` memory and returns failure when `mmap` is denied.
  `device/brcm/rpi5/audio/Module.cpp` returns `EX_ILLEGAL_STATE` when its stream
  context's queues are invalid. Standard `user` init enforces SELinux even with
  the inherited permissive boot argument.

The read-only policy probe used AOSP `sepolicy-analyze POLICY neverallow -n
'neverallow { audioserver hal_audio_default } tmpfs:file { read write map };'`.
It exited 0 without violations, confirming no matching allow. A positive-control
probe against `audioserver audioserver_tmpfs:file` produced the expected allow
violation (exit 255), demonstrating the query can detect existing grants.
These probes do not modify or install policy.

If this USB boot creates the same-labelled queues, enforcement would block the
audio stream path. This is a stronger audio-specific lead than storage speed,
but remains unconfirmed on the running device and does not establish the cause
of the long boot. Next, capture current audio/policy logs after reproducing the
failure. No audio configuration, SELinux policy or image changes have been made,
and no new audio hardware test has passed.

The pinned source provides an on-device capture/export path without ADB:
enable Developer options through Settings > About tablet > Build number (seven
clicks), then System > Developer options > Take bug report > Full > Report.
After completion, Settings > Storage > Documents opens Files; its navigation
menu exposes **Bug reports** while Developer options is enabled. Copy the newest
report ZIP to a separate, already formatted USB drive using **Copy to...**, then
eject that second drive. Do not remove or format the running boot disk. Reports
can contain private identifiers and app logs; do not publish them indiscriminately.
The enabling mechanism is `ContentProviderHelper.DevelopmentSettingsObserver`;
`Shell/BugreportStorageProvider` exposes the report directory read-only, and
`StorageItemPreferenceController` opens DocumentsUI. This path is verified in
source, not yet exercised on the user's Pi; USB/wireless debugging need not be
enabled. No report has yet been generated or retrieved in this investigation.

The user no longer has the earlier working SD and notes that they would have
reported missing audio during the successful playthrough. Use that report as
the working historical baseline; do not require another old-SD test. The user
authorized a USB `userdebug` comparison rebuild on 2026-10-24. It preserves
the source pins, appliance inputs and original artifacts, with disabled network
ADB and no Pi performance changes. The [rebuild plan](exec-plans/active/0001-first-appliance.md#usb-audio-comparison-rebuild-2026-10-24)
records current progress. An unnecessarily clean-output attempt was stopped
after user feedback; the retry reuses the existing compiled cache, with verified
backups before staging-only cleanup. A successful comparison would narrow the regression,
but alone would not isolate SELinux from the other build-variant differences.
No new image has yet passed Pi hardware testing.

### Earlier controller observations

On 2026-09-07 the user reported successful Pi 5 Android boot and installation of
native Android Clone Hero. With the CRKD Les Paul set to **PC / mode 8**, Start
and strum work. Green initially did not select the Guest profile; after the user
replaced its Controller binding from `L2` by pressing the physical Green fret,
the game displayed `Button 1` and Green selected Guest. This establishes
installation, menu access and one corrected binding; that earlier test did not
establish complete gameplay or axes. Manual Clone Hero controller mapping is the
accepted workaround for the current milestone. Automatic mapping is deferred,
does not block the appliance milestone, and requires no further debugging now.
The exact game version and controller firmware were not captured. Keep the
working image and these fixed controller settings.

The [source/input audit](diagnostics/2026-09-07-crkd-input.md) proves that the pinned
Linux 6.18.26 already includes the requested CRKD xpad support, built in at boot.
The user's subsequent [button report](diagnostics/2026-09-07-crkd-button-report.md)
identifies the CRKD in PC / mode 8 as **`1430:4748` X-plorer**, using the already
packaged AOSP X-plorer keylayout. All five fret press/release pairs reach Android,
including Green as BUTTON_A. Before changing any binding, the user reported
Orange acting as Back in the game's menus; the captured Android event for Orange
is BUTTON_L1. The mapper initially showed Logitech Wireless Mouse, whose Android
sources include joystick capability. The user then selected the X-plorer and
found Green bound to L2. Replacing that binding with the physical Green fret made
the game display Button 1 and allowed Green to select Guest. The kernel/xpad path
and Android keylayout function correctly. This issue is not a current RiffBoot
kernel, Android input or flashing problem. Other controls and persistence
remain separate hardware validation; Back, D-pad, earlier strum samples and physical
axis assignments are not fully verified. These limits do not reopen this issue.

The subsequent [Android preset audit](diagnostics/2026-09-07-android-guitar-defaults.md)
finds an empty Android mapping in the official v1.1.0.6142-final APK's XInput
guitar definition, enabled gamepad fallback, and generic defaults Green=LT/L2 and
Red=LB/L1. This matches the observed mismatch and Orange acting as Back;
the inspected APK is an official candidate, not a capture of the installed Pi
version. The accepted conclusion is that Clone Hero's Android build falls back to
generic gamepad mappings instead of selecting the appropriate five-fret preset.
No supported external preset-import interface was found during the investigation.
Future optional compatibility settings are recorded in the
[backlog](BACKLOG.md#clone-hero-guitar-compatibility-mode), with the mechanism
intentionally undecided. The [investigation is closed](exec-plans/completed/0002-crkd-controller.md)
with automatic mapping deferred; no kernel, keylayout, event, APK or image changes
are part of this disposition.

The user reports that the CMA diagnostic SD image displayed the Android boot
animation and then reached the Android OS on the Pi 5 16 GB. Its complete new
export passes all 26 payload checksums. The intended 320 MiB pool is below 1 GiB;
firmware attachment, V3D/VC4 bindings, DRM nodes and HDMI recover with the same
EEPROM. See the [successful controlled test](diagnostics/2026-09-06-cma-boot-success.md).
This is one successful boot of that image, not a game, performance or USB result.
The delayed capture precedes formal boot completion; the later OS observation
comes from the user. Preserve the working SD for the official-game gate below.

### Original failure and diagnosis

The user reports that the compatibility SD image produces irregular SD activity
but no HDMI output on a physical Pi 5. The same Pi, power supply, HDMI cable,
input and port boot an existing LibreELEC SD card. The verified failed-card
capture now proves that Linux and Android native services ran: 25 reviewed
SurfaceFlinger crash reports show Mesa failing to open a DRM device, followed by
an EGL initialization failure and compositor abort. See the
[captured evidence and source trace](diagnostics/2026-09-06-surfaceflinger-drm.md).
The subsequent diagnostic export localizes the failure earlier: firmware
property requests return status zero, the firmware clock provider fails with
`-22`, V3D and HVS cannot obtain their clocks, and `/dev/dri` never appears in
either sample. The live device tree also has malformed CMA data; Linux uses a
5 MiB fallback pool near 4 GiB instead of the intended 320 MiB below 1 GiB.
The [kernel/FDT report](diagnostics/2026-09-06-firmware-clocks.md) separates this
observed sequence from the still-unproven reason for the invalid firmware replies.
The unchanged baseline still has this recorded failure; the CMA variant's
successful comparison is recorded above.

The subsequent user-reported bootloader HDMI diagnostic identifies a **Pi 5
16 GB**, bootloader **`26826259`, `2024/09/23`**, with DISP0
**`HPD=1 EDID=ok #2`** and DISP1 `HPD=0 EDID=none #0`. The visible diagnostics
establish firmware HDMI output and display detection with boot media removed.
They do not establish that the Android card loaded, Linux started or Android
graphics worked. The unconnected second display is expected with one HDMI cable.

The card's two Pi 5 DTBs use a format addressed by a February 2025 EEPROM fix,
making firmware/DTB compatibility a specific candidate. See the
[source audit and its limits](diagnostics/2026-09-06-sd-boot-display.md#firmwaredevice-tree-compatibility-lead).
The returned live tree confirms malformed firmware fixups, and the same EEPROM
release notes also describe a mailbox status-zero correction. No controlled
firmware comparison or minimum EEPROM version has been validated for this image.
The successful single-argument CMA test preserved the installed EEPROM, showing
that a firmware update was unnecessary for this boot.

Read-only inspection of the failed card's boot partition found all 386 expected
files identical to the generated image, including the pinned kernel, device
trees and overlays. See the [boot investigation](diagnostics/2026-09-06-sd-boot-display.md)
for evidence and limits. The user has no UART hardware; continue with the
[non-UART procedure](diagnostics/NON-UART.md). The initial user-operated diagnostic boot successfully
collected and exported kernel/DRM evidence without UART: all 26 payload hashes
pass and both samples completed without reported truncation. No failed-card
configuration, EEPROM setting or upstream pin was changed.

No Pi 5 is attached to the development environment. The user has verified
installation, menu access and a clean playthrough on the earlier SD setup, and
now reports USB boot and game startup as described above. Full controller
coverage, audio measurements, repeat USB boot timing and sustained measured
1080p/60 remain unverified.
Source-level plausibility and application compilation alone do not prove
hardware behavior.
There is no evidence supporting an Android downgrade at this stage.

Host evidence now includes a complete pinned 1,071-project sync, passing
revision/cleanliness checks, successful compatibility partition compilation and
upstream raw-image assembly, clean filesystem checks, exact partition-content
comparison and verified compression/checksums. System/vendor VINTF checks and
full kernel-aware compatibility checks passed on files extracted from the image.
Both RiffBoot apps passed Soong compilation, platform signature/alignment checks
and lint with zero errors. Observed builder-memory failures and recovery are
recorded in the
[active plan](exec-plans/active/0001-first-appliance.md). They provide no evidence
about Clone Hero or Pi compatibility.

As checked 2026-09-05, [Raspberry Vanilla's maintained manifest](https://github.com/raspberry-vanilla/android_local_manifest)
targets Android 17 / AOSP `android-17.0.0_r1`; its
[Pi 5 device tree](https://github.com/raspberry-vanilla/android_device_brcm_rpi5)
is on `android-17.0`. Concrete pins are recorded in `manifest/pins.json`:
AOSP manifest `5bc9a7ce1cd78dd53613bbfd0ebf506e1e4adb0f`, Raspberry Vanilla
manifest `a155dda7f0db82d9b8076c1f39f41db4167fcb73`, Pi 5 device
`25a7ccffe9d769039906859f5641967e1aaa7564` and 17 other replacement-project commits.
The minimally composed Pi 5 baseline has now passed the user-reported game gate.
The official Clone Hero APK must be obtained by a human who accepts its EULA;
this repository and image never include it.

## Built compatibility artifact, 2026-09-06

`out/riffboot-compatibility-rpi5-0.1.0-dev.img.xz` is the stock upstream
`aosp_rpi5-cp2a-userdebug` **SD** image. Its compressed size is 606,271,060 bytes;
it expands to 15,360,000,000 bytes. SHA-256:

```text
fc255fec009b542ec4d2e485cf9178261aa4e535f1c3db9c540c61049f1ffc99
```

The adjacent checksum, build-info and resolved source-manifest files record the
clean pinned upstream and explicit dirty RiffBoot development override. This
artifact contains stock Android HOME/Settings and no RiffBoot apps or Clone Hero
APK. It is the candidate hardware/game baseline before the USB appliance image;
its first user-reported Pi boot/display test failed as described above.
The adjacent `.host-verification.txt` report records the filesystem, content,
VINTF, compression and source-provenance evidence. These static checks do not
establish game installation, graphics, audio or controller behavior.

## Built diagnostic artifact, 2026-09-06

`out/riffboot-diagnostics-rpi5-0.1.0-dev.img.xz` is the isolated
`riffboot_rpi5_diagnostics-cp2a-userdebug` **SD-only** development image. Its
compressed size is 606,270,760 bytes; it expands to 15,360,000,000 bytes. SHA-256:

```text
bee7535ed0e08c99d54150bb75d7bf3f5b85cd416da835c4db704c3d8076b477
```

The raw SHA-256 is
`b8158f8411286dbaf9979c76cbddada383634ac47a8fecac4854873fe1ab4afc`.
All 386 boot files, including kernel, DTBs, overlays, config, command line and
ramdisk, are identical to the original compatibility image. The product adds
only an offline collector and init service; it contains no RiffBoot apps or
Clone Hero APK. The 85 image-derived VINTF/APEX inputs match the baseline except
for the virtualization APEX: its differences trace to the product name and
transitive filesystem/AVB metadata, with unchanged VINTF declarations and
logical executables.

The complete four-job build, upstream assembly, read-only filesystem checks,
partition-content and collector-composition checks, system/vendor/full VINTF
checks, checksum verification and full decompression/raw-hash comparison passed.
Checksum, build-info, resolved source-manifest and host-verification sidecars
are adjacent to the image. Source inputs remain an explicitly recorded dirty
development snapshot with clean pinned upstream projects.

The user has now booted this image on the Pi 5 and returned a complete, verified
diagnostic export. Collector execution and FAT export passed on that boot;
graphics remain failed as described above. Preserve this parent artifact and
the returned logs. The [subsequent spare-SD test](diagnostics/NON-UART.md#current-test-cma-override)
used the CMA variant below and restored graphics on the user's Pi.

## Built CMA diagnostic variant, 2026-09-06

`out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz` is the **SD-only**
single-argument experiment derived from the verified diagnostic raw parent.
Its compressed size is 606,271,424 bytes; it expands to 15,360,000,000 bytes.
SHA-256:

```text
41581f84621bce9f3907b5e2f15dfc4a341f5cebadc175ecc85033d0f89a148e
```

The adjacent raw `.img` has SHA-256
`56d1543298c087a52b73d1a4d94dd2e9c5bcb8ef1bf2ad650b36b9a8da8a5abd`.
Only `cmdline.txt` changes among the 386 boot payload files, by appending
`cma=320M@0-1G`. The other 385 files and every byte outside boot partition 1
are unchanged, including all OS partitions and pristine userdata. EEPROM,
kernel/DTB binaries, graphics configuration and source pins are unchanged.

Generation with four compression threads completed successfully in 4m20s.
Independent final layout, read-only FAT, checksum, XZ integrity, complete
decompression/raw-hash and preserved-parent-hash checks all pass. System/vendor
VINTF and ext4 results carry forward from the byte-identical parent partitions;
they were not rebuilt or rerun. All 69 repository Python tests, launcher policy
checks, 59 real-loopback song assertions, shell checks and manifest validation
passed. CI now installs mtools for the small FAT fixture; GitHub has not run
that workflow in this session.

The `.experiment.json` records parent provenance, exact delta, script/tool
identity, region comparisons and output hashes. The `.img.xz.sha256` and
`.host-verification.txt` are adjacent. Reproduce using the
[fixed-parent helper](BUILD.md#cma-diagnostic-experiment). **This variant booted
into the Android OS on the user's Pi 5 16 GB.** The returned
`out/riffboot-diagnostics-cma320/` export confirms firmware/DRM/compositor recovery;
the [hardware report](diagnostics/2026-09-06-cma-boot-success.md) records its limits.
Packaging sidecars remain historical host-only records; the separate
`.hardware-observation.json` records the later user test.

## Built USB appliance artifact, 2026-09-08

`out/riffboot-rpi5-0.1.0-dev.img.xz` is the first packaged
`riffboot_rpi5-cp2a-user` **USB** development image. Its compressed size is
595,158,592 bytes and its SHA-256 is:

```text
e130b739aeecace19cae7c85e6c0048065473b48f86b7ec12bcc39e10f105541
```

The raw image expands to 15,360,000,000 bytes and has SHA-256
`73117bab12be50ffb2097a680fbff830c343bace5b19fc6be06959a42c0402cc`.
Filesystem, partition-content, kernel/input/CMA, app composition/signature,
image-derived VINTF, XZ integrity and full decompression checks passed. This is
a host-verified development artifact, not a published release or a hardware
acceptance result. It contains no Clone Hero APK or songs.

## Official game metadata

The [official release](https://clonehero.net/releases/v1.1.0.6142/), rechecked on
2026-09-07 against the publisher's release page and GitHub release metadata, is
`v1.1.0.6142`. Its Android link points to the `clonehero-game/releases` GitHub
release, and the publisher page lists SHA-1
`9123ee69435df799220380e273edbd998a58db4e`. The GitHub release asset's published
SHA-256 is
`76973cb440e00c48fb120e73709313af40af4072a1a14363d20c00227ba75678`.
The [EULA](https://clonehero.net/eula/) must be affirmatively accepted before
the appliance downloads the game. No APK is packaged or redistributed by
RiffBoot.

After the user reported installation and manually corrected Green, the official
candidate APK was downloaded for local static input analysis under ignored
`.work/controller-input-analysis/`. Both publisher hashes match. Its package is
`com.srylain.CloneHero`, version name `v1.1.0.6142-final`, minimum SDK 25 and target
SDK 36, with `arm64-v8a`, `armeabi-v7a` and `x86_64` libraries. The existing APK
identity/ABI checker passes. These facts describe the inspected candidate; the
installed Pi version remains uncaptured, and the host inspection does not prove
candidate installation, launch or gameplay. See the
[APK and preset evidence](diagnostics/2026-09-07-android-guitar-defaults.md#published-apk-evidence).
On a local APK, run:

```sh
./scripts/check-apk.py /path/to/clone-hero.apk \
  --aapt2 .tools/sdk/android-37.0/aapt2 --json
sha256sum /path/to/clone-hero.apk
```

This records identity/ABI/SDK data; it does not prove install or playback. A
locally calculated SHA-256 alone is an observation; compare it with the
publisher's release-asset digest when one is provided.
Do not invent an Android 17 install SDK floor; observe PackageInstaller's actual
result, without using target-SDK bypass flags.

## Minimal Pi-side gate

**Passed by user report on 2026-09-07:** Android boots, the native APK installs,
and the game plays through cleanly with manual controller mapping accepted.
Preserve the working CMA diagnostic SD. The original untouched compatibility
image remains the failed reference. The procedure below is retained for future
baseline reproduction, not a request to repeat the completed test. Exact APK
identity, measured performance, full control/axis coverage and persistence still
belong in the acceptance record. Automatic fresh-install mapping remains deferred.

1. Boot the working CMA diagnostic SD with the same HDMI, stock power/cooling
   and keyboard/mouse. Preserve its completed export before installing anything.
   If starting from another card, use the exact CMA artifact and checksum above
   and flash only spare SD media. Future source-built diagnostics include the
   workaround through the [board layer](design-docs/0003-pi5-cma.md), but have
   not yet been flashed on this Pi.
2. On another computer, affirmatively accept the official Clone Hero EULA and
   obtain the Android APK directly from its official distribution page. Verify
   the publisher checksum above, then copy the APK to a FAT32/exFAT USB drive.
   The stock image's Browser2 can display web pages but has no download handler.
3. On the Pi, open the USB drive in Files and select the APK. Complete Package
   Installer's ordinary confirmation prompts. If prompted, approve the source
   for this requested installation; do not use target-SDK bypass flags.
   Record package, version,
   APK SHA-256 (a local observation, not an official checksum) and install result.
   Connect networking in Settings if needed.
4. Launch and confirm that the game reaches its menu. Then select the personal
   song directory, scan a legally owned test song, and test play at the 1080p/60
   target with HDMI audio. Record installation and menu results even if song or
   controller setup needs more work. Capture exact on-screen errors on failure.
5. Keep the CRKD Les Paul in **PC / dial 8** and use Clone Hero's manual controller
   mapping where needed; this is accepted for the current milestone. The physical
   Green fret has already been rebound successfully as Button 1 and selects Guest;
   verify the remaining frets and controls, reconnect behavior and persistence.
   Also try a generic USB controller and Bluetooth if available. Do not infer the
   need for kernel drivers without observing failure.

## Appliance acceptance after the gate

For the default USB appliance image, flash
`out/riffboot-rpi5-0.1.0-dev.img.xz` to spare USB media, and use an existing EEPROM
boot order that permits USB. Do not overwrite EEPROM settings. First boot with
the working SD set aside and only the USB boot storage attached, then test
insertion of a song drive. Fixed `sda`
mount paths may fail if another disk enumerates first; this is a known limitation.

Additionally verify first-run EULA/download/install,
game exit/crash fallback, missing-package recovery, user-confirmed startup
launch, access to Settings, USB/LAN song imports, rescan, persistence across a
documented OS update, restart/shutdown and network ADB disabled.

Exercise installer accept/decline, interrupted downloads, HOME process reclaim
during manual play, process termination/reboot during installer confirmation,
and EULA renderer failure. Each must return to a usable shell or explicit retry.
Require one automatic attempt per boot, no repeat after game exit/crash, and a
working Settings escape without ADB. The expected song folder is
`Internal shared storage/RiffBoot/Songs`; verify the current game's actual folder
selection labels and recursive scanning of import wrappers before finalizing
user-facing instructions.

## Security and release posture

The maintained board configuration requests `androidboot.verifiedbootstate=orange`
and `androidboot.selinux=permissive`, and has no recovery partition. User-build
enforcement must be observed on the chosen AOSP init configuration; a `user`
label alone is not evidence of a secure boot chain. Standard AOSP test keys are
development keys. Before public release, record SELinux mode, AVB/boot integrity
limitations, signing/key custody, upgrade/recovery behavior and required source
and license notices. Do not claim production hardening from local app tests.

There are no RiffBoot telemetry or background update services. RiffBoot appliance
products explicitly disable TCP ADB defaults. The compatibility image retains
upstream userdebug behavior, including USB ADB. On the appliance, confirm there
is no TCP listener on port 5555 after boot; development ADB, if enabled for
diagnosis, must be an explicit choice.

## Evidence record required before release

Record board/RAM, power/cooling, boot medium, display/mode, controller/mode,
image name/checksum, resolved source manifest, game version/hash/provenance,
steps/results and logs. A 1080p/60 claim requires sustained representative play
and recorded frame pacing/audio behavior at stock settings. Any downgrade or
tuning proposal needs a reproducible failure, comparison and rollback path.
