# Firmware clocks and malformed CMA on the diagnostic Pi boot

Recorded 2026-09-06 UTC from the user's returned `out/riffboot-diagnostics/`
export. This continues the [SurfaceFlinger/DRM investigation](2026-09-06-surfaceflinger-drm.md).
The user operated the Pi; all analysis and image preparation here run on the
builder. This report records the failed boot and experiment design. The user's
subsequent [successful CMA boot](2026-09-06-cma-boot-success.md) resolves the
reported display failure on that Pi; the official-game gate remains open.

## Evidence integrity and scope

The export contains 28 files totaling 1,747,960 bytes. All 26 payload checksums
pass, collection and export completion markers are present, and both samples
report successful commands and sinks with no truncation. Samples span roughly
15–17 and 47–49 seconds of uptime. Their 1970 wall clock is unset, not a capture
date. This verifies the diagnostic collector and FAT export on the user's Pi.

| Evidence | SHA-256 |
| --- | --- |
| Export `SHA256SUMS` | `f616810e2706ba5858634cb68858a1cdeb58ba047ac1158c9d8c660753750a8d` |
| Export `COMPLETE.txt` | `6e4e3ecb835ffd3d89687cfb9615c9d42c581fb0b74b42ee079fe9a056239c2a` |
| Live FDT, 80,447 bytes | `4deba79c9aedff807edd123283771f655e1990d62e5fd5314ebb3cc1af1973e4` |

An independently checked, read-only copy and verification records are preserved
under ignored `.work/boot-investigation-20260906/returned-diagnostics/`.
Full logs and decoded trees stay local because they contain device identifiers.
This report omits serial numbers and MAC addresses.

The boot identifies the diagnostic Android 17/API 37 userdebug product and
kernel `6.18.26-gd03813ae6d7f-v8`. The live tree confirms EEPROM revision
`2682625908f5585e5f4832bb82e74e7d757ec48f`, built 2024-09-23. Linux recognizes
the 16 GiB memory map, apart from its reserved intervals; the evidence does not
suggest that Linux simply cannot address a 16 GB board.

## Observed failure chain

Both samples have no `/dev/dri`, and `/sys/class/drm` contains only `version`.
The delayed sample still has SurfaceFlinger restarting and no boot-completed
property. The relevant kernel sequence is:

```text
OF: reserved mem: invalid size property in 'linux,cma' node.
cma: Reserved 5 MiB at 0x00000000ffa00000
raspberrypi-firmware: Request 0x00010007 returned status 0x00000000
raspberrypi-clk: probe with driver raspberrypi-clk failed with error -22
vc4-drm axi:gpu: Couldn't stop firmware display driver: -22
vc4_hvs: Couldn't get core clock
platform 1002000000.v3d: deferred probe pending: v3d: Failed to get V3D clock
```

Device prefixes are shortened above; original lines remain in the checksummed
`after-30-seconds/dmesg.txt`. Earlier firmware tags `0x1`, `0x3` and `0x30046`
also return status zero. The V3D driver is present but cannot finish probing.
The graphics overlay is applied and its relevant nodes are enabled. An absent
driver or a missing overlay is therefore not the observed problem.

The source corresponding to the running kernel explains the clock failure:

* The [firmware property driver](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/drivers/firmware/raspberrypi.c)
  sends a coherently allocated buffer on mailbox property channel 8. A completed
  transaction whose buffer header still says request-pending (zero), instead of
  success (`0x80000000`), returns `-EINVAL` (`-22`). These messages do not report
  a mailbox timeout.
* Tag `0x10007` requests the available clocks. The
  [clock provider](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/drivers/clk/bcm/clk-raspberrypi.c)
  aborts initialization when this request fails. The live V3D clock reference
  points to this provider, and HVS requests its core/display clocks.
* The [HVS bind path](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/drivers/gpu/drm/vc4/vc4_hvs.c)
  fails when its core clock is unavailable. The BCM2712
  [V3D probe](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/drivers/gpu/drm/v3d/v3d_drv.c#L364-L366)
  returns the clock lookup error before DRM registration.
  Neither graphics path becomes usable; Mesa then cannot open a DRM device and
  SurfaceFlinger aborts as in the earlier card capture.

The sequence **invalid firmware replies → missing firmware clocks → failed GPU
probe → no DRM devices → compositor failure** is supported by logs and source.
The reason the firmware replies remain zero is not yet proven.

## Device-tree findings

The root and `/reserved-memory` declare two address cells and two size cells.
Comparison uses the actual pinned base DTB and configured overlay binaries,
already verified byte-for-byte against the original compatibility image.

| Live property | Actual encoding | Required encoding / consequence |
| --- | --- | --- |
| `/reserved-memory/linux,cma/size` | One cell, `<0x14000000>` | Two size cells; Linux rejects the intended 320 MiB default pool |
| `/reserved-memory/linux,cma/alloc-ranges` | `<0 0 0 0x40000000>` | Valid four-cell interval, below 1 GiB |
| `/reserved-memory/nvram@0/reg` | Three cells, `<0 0x3fd162e0 0x38>` | Four cells; Linux rejects this reservation |
| `/axi/vc_mem/reg` | Three cells, `<0x3fc00000 0x40000000 0xc0000000>` | Four cells under this bus; DTC reports malformed data |

The base CMA size is valid. Both pinned `vc4-kms-v3d.dtbo` and `cma.dtbo` supply
one-cell sizes; `dtoverlay=cma,cma-320` accounts for the final malformed value.
This is upstream overlay data after processing by the installed firmware, not
evidence of corrupt card files. The malformed NVRAM and added `vc_mem` values
appear during firmware fixups. The mailbox node, firmware clock node, main DMA
translations and V3D clock reference match the base tree.

The exact [reserved-memory parser](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/drivers/of/of_reserved_mem.c)
rejects the CMA size's byte length. The compiled `CONFIG_CMA_SIZE_MBYTES=5`
then accounts for the fallback pool observed near 4 GiB.

## Competing explanations and selected experiment

The malformed CMA pool provides a testable path to bad firmware-buffer placement.
Firmware property calls use `GFP_ATOMIC`. In this noncoherent configuration,
the [direct DMA allocator](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/kernel/dma/direct.c)
can service these from the DMA32 atomic pool. The
[atomic pool initializer](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/kernel/dma/pool.c)
preferentially obtains backing pages from default CMA when it is in the applicable
zone. Both 1 MiB atomic pools initialize successfully in this capture. Their
backing may therefore be near the observed fallback CMA at `0xffa00000`, rather
than in the intended sub-1-GiB interval.

This is a hypothesis: actual property-buffer and pool addresses were not
captured, and a definitive Pi 5 property-channel address limit was not established.
An [upstream Linux report about Pi 4 atomic DMA placement](https://lkml.iu.edu/hypermail/linux/kernel/2007.3/08947.html)
supports the mechanism, but does not establish it on this Pi 5.

The older EEPROM is also relevant. Raspberry Pi's
[2025-02-11 release notes](https://github.com/raspberrypi/rpi-eeprom/blob/6609691dc45f92bc0a8bbd1ac92dd0c0ff54ab5c/firmware-2712/release-notes.md)
describe both a mailbox memory-ordering correction for status-zero replies and
consistent handling of root size cells set to two. The linked
[firmware issue](https://github.com/raspberrypi/firmware/issues/1944)
was resolved with a firmware barrier on another Pi 5/OS; its intermittent symptoms
do not prove an EEPROM fix will resolve this board's failure.

The selected test changed just the diagnostic image's kernel command line:

```text
cma=320M@0-1G
```

This uses the existing kernel's [CMA command-line override](https://github.com/raspberry-vanilla/android_kernel_brcm_rpi/blob/d03813ae6d7f/kernel/dma/contiguous.c)
to request the size and address interval already intended by the boot overlays.
It changes no clock, governor, EEPROM, kernel binary or upstream pin. This is a
controlled diagnostic, not a measured performance tweak or an accepted release
fix. A new copy of the upstream-assembled diagnostic image keeps the collector's
fresh-boot state. Removing the test card restores the previous boot choice.

The [reproduction command](../BUILD.md#cma-diagnostic-experiment) and
[spare-SD procedure](NON-UART.md#current-test-cma-override) describe the artifact
and test. Host packaging and the [hardware comparison](2026-09-06-cma-boot-success.md)
are complete. Future source builds carry the workaround through the
[board layer](../design-docs/0003-pi5-cma.md).

## Prepared image and host verification

The resulting SD artifact is
`out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz` (606,271,424 bytes),
SHA-256 `41581f84621bce9f3907b5e2f15dfc4a341f5cebadc175ecc85033d0f89a148e`.
The adjacent 15,360,000,000-byte raw `.img` has SHA-256
`56d1543298c087a52b73d1a4d94dd2e9c5bcb8ef1bf2ad650b36b9a8da8a5abd`.
It contains fresh diagnostic userdata, without the captured device logs.

`scripts/make-cma-diagnostic.py` verified the exact parent hash and original
build/source provenance before copying. It verified the same 386 boot payload
names, exactly 385 unchanged file hashes, the requested command-line readback,
unchanged geometry and byte-identical regions before and after boot partition 1.
An independent check then passed `sha256sum --check --strict`, the raw-layout
validator, `xz --test`, full decompression size/hash comparison, and `fsck.fat
-n -v` on a read-only extracted boot filesystem. A final full parent hash still
matches `b8158f8411286dbaf9979c76cbddada383634ac47a8fecac4854873fe1ab4afc`.
No physical card, loop device, mount, EEPROM or AOSP build was involved.

The raw construction/compression completed in 4m20s with four threads and maximum
reported RSS 587,392 KiB. No extra swap or host configuration was needed.
All 69 Python tests passed, including 12 new focused constructor tests and a
small real FAT fixture. Launcher policy tests, all 59 real-loopback song
assertions, manifest validation and shell checks also passed. Independent review
checked the BCM2712 driver citation, the exact CMA parameter parser, and the
image helper's preservation/refusal behavior.

The adjacent `.experiment.json`, `.img.xz.sha256` and `.host-verification.txt`
record the recipe and results. Detailed command output and read-only FAT copy
are in ignored `.work/boot-investigation-20260906/cma-host-verification/`;
generation and verification logs are in `.work/logs/`. This confirms image
construction and integrity, not that the CMA change fixes the Pi.

## Comparison criteria used for the Pi test

| Check | Previous export | Meaning of the next result |
| --- | --- | --- |
| Live kernel command line | No CMA override | Must contain exactly the new override to identify this experiment |
| Default CMA reservation | 5 MiB at `0xffa00000` | Require 320 MiB wholly below `0x40000000`; otherwise the intended test did not take effect |
| Firmware requests and clock probe | Status zero; clock probe `-22` | Firmware identification and downstream GPU binding, with those errors absent, would support the placement hypothesis |
| Deferred V3D and DRM nodes | Missing V3D clock; no `/dev/dri` | Binding/render nodes would show progress beyond the original graphics block |
| SurfaceFlinger and HDMI | Restarting; no usable Android display established | A stable compositor and user-observed HDMI are separate checks |

The original invalid-DT warning may remain: this experiment does not rewrite the
live FDT. Check the actual CMA reservation rather than requiring that warning to
disappear. Successful requests may be silent; use firmware identification and
downstream device state as well as the absence of errors. The collector records
V3D binding and DRM nodes, but does not directly capture the firmware clock
provider's sysfs binding or a clock summary.

If the pool moves correctly and the same clock failure persists, default CMA
placement is insufficient to explain the fault. A separately selected official
EEPROM experiment with preserved configuration becomes a useful next candidate;
no EEPROM operation has been performed or authorized by this image. If clocks
and DRM recover, retain the capture and confirm HDMI before selecting a durable
upstream-compatible correction. Neither outcome alone verifies Clone Hero,
controllers, audio, USB boot or 1080p/60.
