# Investigating the Pi 5 boot failure without UART

The compatibility image's first user-reported test produced no HDMI output.
Its boot files match the original image. The completed failed-card capture
proves Android native startup followed by repeated SurfaceFlinger/Mesa failures.
The user's subsequent diagnostic export contains complete kernel/live-FDT/DRM
evidence; see the [firmware-clock report](2026-09-06-firmware-clocks.md).
The subsequent CMA test **booted into Android on the user's Pi**, and its new
export confirms graphics recovery. See the [successful comparison](2026-09-06-cma-boot-success.md).
The next step is the [official-game test](../COMPATIBILITY.md#minimal-pi-side-gate)
on that working card; no reflash is needed.
The user has no UART hardware. This procedure takes priority over the UART
alternative in the [initial investigation](2026-09-06-sd-boot-display.md).

The failed card remains evidence. Steps 1 and 2 and both diagnostic boots are
completed on this device and retained below for reproducibility. The
[CMA test](#current-test-cma-override) used a separate diagnostic image with
one boot argument on spare SD media, without UART or networking requirements.
Do not reflash the failed card or change its files.

## 1. Read the built-in HDMI diagnostics with the card out

Power off the Pi. Leave the Android SD card out, disconnect other boot media
and Ethernet, and retain the HDMI cable/input/port that worked with LibreELEC.
Power on and allow the bootloader to reach its diagnostics page. Do not start
network installation.

Record the displayed model/RAM, bootloader version/date, boot order, and HDMI
HPD/EDID status. Omit the serial number and MAC address from shared evidence.
Raspberry Pi documents this [boot diagnostics procedure](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#boot-diagnostics).

A visible page establishes that the EEPROM bootloader runs and its HDMI output
works. `HPD=1 EDID=ok` records display detection and EDID read success for that
port. It does not establish that the Android card loads or Linux KMS works.
An absent page is inconclusive: EEPROM `DISABLE_HDMI=1` can suppress it, and
the actual EEPROM configuration has not been read. Keep any observed error
verbatim instead of assigning it to Android.

### Result reported on 2026-09-06

The user reports a visible page identifying a **Raspberry Pi 5, 16 GB**, with
bootloader **`26826259`, `2024/09/23`** and:

```text
DISP0: HDMI HPD=1 EDID=ok #2 DISP1: HPD=0 EDID=none #0
```

The firmware HDMI/display-detection check has passed on DISP0. A disconnected
DISP1 is expected with one HDMI cable. At that stage Android graphics remained
failed; no-media diagnostics could not locate that
failure. The read-only capture below was completed before another Android boot.

The reported EEPROM predates a fix for the root size-cell format used by both
shipped Pi 5 DTBs. The [firmware/DTB audit](2026-09-06-sd-boot-display.md#firmwaredevice-tree-compatibility-lead)
records that concrete lead and related upstream display evidence. It is not a
confirmed cause or a validated minimum EEPROM requirement for Android. Preserve
the failed state before selecting a firmware or image experiment.

## 2. Capture the failed card without writing it

The WSL `/mnt/d` mount exposes FAT files only. Windows allowed partition queries
but denied this process a read-only open of the physical disk. An **Administrator
PowerShell window** is needed for the prepared capture helper. This is a Windows
access restriction; no card repair or remount is needed.

[`scripts/capture-sd.ps1`](../../scripts/capture-sd.ps1) resolves the selected boot
drive letter to its physical disk, rejects Windows system/boot disks and
unexpected partition geometry, and opens the source with `FileAccess.Read`.
It copies exactly 15,360,000,000 bytes: the existing image's partitioned region,
including boot/system/vendor/metadata/userdata. The remainder of the larger
physical card is outside this snapshot. It computes SHA-256 during capture and
writes `.sha256` and `.capture.json` sidecars. It does not lock, dismount, repair
or write the card, and refuses to replace an existing output or partial file.

Keep the card in the Windows reader at `D:`. For this builder, run the following
in an Administrator PowerShell window. The script is read from the repository
and the capture is written to your Windows Downloads folder:

```powershell
$riffbootRepo = '\\wsl.localhost\Ubuntu-22.04\home\bighoss\src\riffboot'
$capturePath = Join-Path $env:USERPROFILE 'Downloads\riffboot-failed-card.img'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$riffbootRepo\scripts\capture-sd.ps1" -DriveLetter D -OutputPath $capturePath
```

On another builder, change the repository/output path and drive letter. The
output must be in an existing local Windows folder with at least 15.36 GB free.
UNC paths and directory junctions/symlinks/mount points are rejected so an alias
cannot redirect output onto the source card. If Downloads is redirected, choose
another ordinary local Windows folder. Keep the capture local: it includes
userdata. A failure may leave `.partial` files or sidecars; use a new output name
for a later attempt. The completed image name is published last. Do not treat a
partial capture as a valid image. The execution-policy option applies only to
that PowerShell process.

Back in WSL, use the Windows path printed by the capture helper (replace `NAME`
below) to verify the capture and inspect it against the preserved original.
The captured file stays on the Windows disk; extracted evidence is stored in
ignored `.work/`:

```sh
captured_image=$(wslpath -u 'C:\Users\NAME\Downloads\riffboot-failed-card.img')
(cd "$(dirname "$captured_image")" && sha256sum --check riffboot-failed-card.img.sha256)
./scripts/inspect-boot-evidence.py \
  --image "$captured_image" \
  --baseline .work/aosp/out/target/product/rpi5/RaspberryVanillaAOSP17-20260905-rpi5.img \
  --output .work/boot-investigation-20260906/failed-card-evidence
```

The [offline inspector](../../scripts/inspect-boot-evidence.py) accepts only
regular image files, validates the existing Raspberry Vanilla layout and refuses
an existing output directory. It uses upstream `e2image` and read-only `debugfs`
on temporary sparse filesystem copies, without mounting or replaying a journal.
It inspects ext4 mount/write fields, selected runtime directories and bounded
logs: `misc/riffboot-diagnostics` (first, to preserve deliberate captures),
`system/dropbox`, `tombstones`, `anr`, `misc/bootstat` and `misc/logd` under
userdata, plus selected metadata directories. Extracted filenames are generated
locally; filenames from the image are not interpolated into commands.

Extraction is capped at 1 MiB per log, 8 MiB of log contents, 256 listed entries
and two nested directory levels per partition. Listings and tool diagnostics
are capped at 256 KiB per output stream. `debugfs` commands time out after 30
seconds; temporary `e2image` extraction allows five minutes. The tool requires
11.65 GB free temporary space conservatively, though pristine sparse copies
consume only a few MiB. System/vendor comparison streams bytes without copies.

Read `failed-card-evidence/report.json` and the referenced listings/extracts.
The optional baseline also checks the captured system/vendor partition bytes.
Limits and tool errors are part of the report; a truncated or unreadable log is
not evidence of an empty log. No log file, mount counter or directory alone
establishes a successful Android boot or working graphics. Changes must be
interpreted against the original image and any actual log contents. If the
filesystem is damaged or needs journal recovery, preserve the capture: this
tool does not repair or replay it.

## 3. Capture kernel/DRM state on a separate diagnostic SD image

The verified capture's SHA-256 is
`e9b889eb6eb2f91b81c430c8a19299e61766114c33be8a4e5b8d2065cc479e0d`.
System/vendor match the pristine image. The reviewed native crash reports show
Mesa failing to open a DRM device before SurfaceFlinger aborts. They do not
contain the kernel messages needed to explain missing or unusable render nodes.
Another router check is therefore optional; it is not needed to prove Linux ran.

The original collector-only diagnostic product was built from the earlier
snapshot with the command below. Today's source also includes the tested CMA
board layer; the existing older artifact and its sidecars are preserved.

```sh
./scripts/build.sh --diagnostics --jobs 4
```

The completed artifact is `out/riffboot-diagnostics-rpi5-0.1.0-dev.img.xz`, with
checksum, build-info, pinned source-manifest and host-verification sidecars.
**Build and host verification passed; the user's diagnostic Pi boot returned a
complete export with all 26 payload checksums passing.** The collector and FAT
export worked. Its logs still show failed firmware clocks, no DRM devices, and
SurfaceFlinger restarting.
Its SHA-256 is
`bee7535ed0e08c99d54150bb75d7bf3f5b85cd416da835c4db704c3d8076b477`;
the [artifact record](../COMPATIBILITY.md#built-diagnostic-artifact-2026-09-06)
lists its size and verification details. That original artifact keeps the
same kernel, DTBs, overlays and graphics settings as the failed image, and adds
only offline evidence collection. It does not attempt a graphics fix.

### Current test: CMA override

The completed test used `out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz`.
It is a fresh copy of the verified diagnostic parent with only
`cma=320M@0-1G` appended to `cmdline.txt`. The live tree's malformed CMA size
caused a 5 MiB fallback pool near 4 GiB; this test restores the intended 320 MiB
below 1 GiB using the kernel command line. It leaves EEPROM unchanged. The
[evidence report](2026-09-06-firmware-clocks.md) explains the hypothesis and
outcomes to compare. This CMA variant has now **booted into Android on the Pi**.
Image generation, read-only FAT/layout checks, checksums and full decompression
passed; see its [artifact record](../COMPATIBILITY.md#built-cma-diagnostic-variant-2026-09-06).

The procedure below is retained for reproduction or a fresh comparison. It is
already complete on the user's Pi; proceed to the game test on the existing SD.

1. Verify the image against its adjacent `.img.xz.sha256` file. On the builder:
   `cd out && sha256sum --check riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz.sha256`.
2. In Raspberry Pi Imager, select this `.img.xz` as a custom image and select the
   **spare SD card** as the destination. Flash and verify it. This erases that
   selected card; preserve the original failed card and capture.
3. Insert the diagnostic SD card into the same Pi with the same power and HDMI
   configuration, disconnect other boot media, and power on. Wait **five minutes**.
   The display may remain blank if the original graphics failure persists.
   Record whether HDMI stays blank, displays an error, or reaches Android.
4. Power off, move the diagnostic card to the computer, and copy the
   `riffboot-diagnostics` folder from its boot partition to a **new** local folder:
   `out/riffboot-diagnostics-cma320/`. Preserve the previous
   `out/riffboot-diagnostics/` export. Keep the card unchanged during review.
5. Check for `COMPLETE.txt` and verify the copied files against `SHA256SUMS`
   before interpreting the logs. On the builder, run `sha256sum --check SHA256SUMS`
   from inside the copied folder. Preserve partial output if either check fails.

On this Windows/WSL builder, the image folder is
`\\wsl.localhost\Ubuntu-22.04\home\bighoss\src\riffboot\out`.
Select `riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz` from that folder, or copy it
and its checksum sidecar to an ordinary Windows folder first.

The collector starts without waiting for the UI, saves immediate and delayed
samples under userdata, and attempts
to export a new `riffboot-diagnostics` folder onto the diagnostic card's boot
partition. A completed export includes `SHA256SUMS` and `COMPLETE.txt`.

Existing evidence is not overwritten. Collection runs only once per freshly
flashed diagnostic image, including when an attempt is interrupted. Do not delete
partial evidence to retry; preserve it and reflash the spare diagnostic card if
a fresh attempt is needed. If FAT export fails or `COMPLETE.txt` is absent, the
userdata copy remains available through the read-only capture/inspector procedure
above (use a new capture filename). The inspector prioritizes that directory but
retains its per-file/total extraction caps; consult truncation flags.
For a CMA diagnostic-card capture, select the new
`out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img` as `--baseline`. For the
earlier unmodified diagnostic card, use its preserved diagnostic raw parent.
The original compatibility raw image has different system/vendor contents
because of the diagnostic product and collector.

The diagnostic product is SD-only, userdebug, and temporary. It adds no network
listener and collects no game files; kernel/device logs can still contain device
identifiers, so keep them local for review. The previous export verifies collector
execution on that Pi boot; the CMA variant's returned export also passed. Individual command
timeouts total at most 227 seconds before small shell/filesystem overhead;
uninterruptible kernel
storage I/O can exceed shell timeouts. The adjacent checksum and experiment
record identify the exact image for this test.

## 4. Observe Ethernet if available

Use this after preserving the failed state. Booting Android can normally write
metadata/userdata; use a copy if the physical failed card must stay untouched.
Connect Ethernet, keep stock power and the same HDMI chain, then inspect fresh
router DHCP events associated with that boot. A link LED or old lease alone
does not establish that Android started.

The pinned image enables Ethernet and defaults to DHCP. Its NetworkStack source
constructs DHCP option 60 as `android-dhcp-` plus the OS release, normally
**`android-dhcp-17`** here:
`packages/modules/NetworkStack/src/android/net/dhcp/DhcpPacket.java`.
Ethernet defaults are in `frameworks/base/core/res/res/values/config.xml` and
`packages/modules/Connectivity/service-t/src/com/android/server/ethernet/`.

The Pi EEPROM can also request DHCP when attempting network boot. Its PXE
identifier is **`PXEClient:Arch:00000:UNDI:002001`**, as documented in the
[network boot sequence](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#network-booting).
Both stages use the onboard Ethernet interface, so a router entry without the
client identifier or boot timing can be ambiguous.

If the router can capture packets, collect a short DHCP/ARP capture on its LAN
interface. An ordinary WSL capture or another computer behind a switch may miss
the packets; the router is the useful observation point. No router or Pi remote
administration service needs to be enabled for RiffBoot.

```sh
tcpdump -ni REPLACE_WITH_ROUTER_LAN_INTERFACE -vvv -s0 \
  -w rpi5-boot-dhcp.pcap 'udp port 67 or 68 or arp'
```

Stop after the test and inspect option 60. A fresh Android-specific request from
this Pi is evidence that Linux and substantial Android networking services ran.
It does not prove that SurfaceFlinger, HDMI, the launcher or Clone Hero works.
A PXE request proves bootloader networking only. No observed request is
inconclusive and may simply reflect the capture position or lack of a link.

## Other available evidence

The shipped kernel has `CONFIG_NETCONSOLE` disabled. Adding a `netconsole=`
argument therefore cannot provide kernel logs over Ethernet in this image.
Pstore/ramoops support is built in, but the inspected boot configuration and base
DTB contain no configured ramoops region. There is no basis for expecting a
previous kernel console log on the FAT partition. These are source/configuration
observations, not a runtime pstore test.

USB ADB is an optional diagnostic path only when suitable independent Pi power
is already available. The native USB peripheral controller is on the USB-C power
connector; the USB-A ports are host ports. A normal USB-C PSU occupies the needed
data connector. Do not introduce improvised GPIO power or assume a PC port can
power this test adequately. See Raspberry Pi's
[USB OTG application note](https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-009276-WP-1-Using%20OTG%20mode%20on%20Raspberry%20Pi%20SBCs).

With an existing supported power arrangement and a data connection, `adb devices
-l` can reveal whether adbd/gadget initialization was reached. This exact stock
userdebug image requests `persist.sys.usb.config=adb`, is debuggable/unlocked,
and has no `ro.adb.secure=true` override in the inspected properties. Pinned
`packages/modules/adb/daemon/main.cpp` therefore permits no-auth USB ADB by
default in this configuration; actual enumeration remains untested. If it says
`unauthorized`, screen authorization would still be required. No enumeration
does not localize a failure. TCP ADB is not enabled by this procedure.

If USB ADB is available and authorized, useful read-only captures include
`adb shell getprop`, `adb shell dmesg`, `adb logcat -b all -d`, and
`adb shell dumpsys SurfaceFlinger`. Save them on the host. A command may fail
because of its runtime permissions; record that rather than changing defaults.

An already-running known-good OS may expose `vcgencmd bootloader_version` and
`rpi-eeprom-config` as read-only commands. Their availability in the user's
LibreELEC installation is not established. Bootloader HDMI diagnostics avoids
depending on another OS's services or EEPROM-update policy.

## Recorded status and decision rule

The original pristine image has userdata/metadata mount count `0`, no last-mount
time, and none of the probed Android runtime directories. This is a baseline
observation on the builder, not a result from the failed card.

Host validation of the final tools passed: 42 Python tests, launcher policy
checks, all 59 song-transfer assertions, shell/manifest checks and 35 Windows
capture assertions. The Windows tests used synthetic memory streams/files and
a temporary junction, with no physical-disk access. The final real-image
self-baseline inspection is preserved at
`.work/boot-investigation-20260906/pristine-final/report.json`; its system and
vendor hashes match the original artifact record. The Windows CI job is authored
but has not been run by GitHub in this session.

The no-media HDMI result and failed-card capture have both been received and
analyzed. At least one boot reached Android native services; repeated Mesa/DRM
initialization failure explains the captured SurfaceFlinger aborts. No
Android-specific DHCP or USB ADB result is needed to establish that progress.
The diagnostic export localizes the failure to firmware property replies and
missing graphics clocks, with malformed CMA and firmware-generated device-tree
data. The CMA comparison restored firmware, V3D/VC4, DRM and compositor startup
without changing firmware or other live-tree data. The user subsequently reached
the OS. The exact firmware-buffer mechanism remains unmeasured, but the tested
override is sufficient for this successful boot. Results are in the
[hardware report](2026-09-06-cma-boot-success.md) and
[active plan](../exec-plans/active/0001-first-appliance.md). Preserve both exports
and the working SD for the next official Clone Hero installation/play test.
