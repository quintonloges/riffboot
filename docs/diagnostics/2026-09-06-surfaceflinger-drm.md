# Failed-card evidence: Android starts, graphics initialization fails

Recorded 2026-09-06 UTC from the user's preserved SD capture. This supersedes
the unknown-boot-stage assessment in the [initial report](2026-09-06-sd-boot-display.md).
The later [kernel/FDT report](2026-09-06-firmware-clocks.md) now localizes the
graphics block to firmware replies and missing clocks. The separate diagnostic
boot and FAT export described below have been completed by the user.
The subsequent [CMA-only test](2026-09-06-cma-boot-success.md) restored HDMI and
booted Android on that Pi without changing EEPROM or the kernel binary. This
report preserves the earlier failure evidence; the official-game gate is next.

## Capture and host verification

The completed `riffboot-failed-card.img` is 15,360,000,000 bytes, covering every
partition of the 31,914,983,424-byte source card. Its full SHA-256 was independently
recomputed on the builder and matches the user, checksum sidecar and capture
metadata:

```text
e9b889eb6eb2f91b81c430c8a19299e61766114c33be8a4e5b8d2065cc479e0d
```

`scripts/inspect-boot-evidence.py` completed against the preserved original raw
image without mounting either image or replaying ext4 journals. Geometry passes;
captured system and vendor partitions match the pristine image byte-for-byte.
All 386 expected FAT boot files were also extracted from this capture and
matched against the original image; only the two previously observed Windows
indexing files are extra. There is no observed boot/system/vendor corruption.
Userdata's mount count is 1 versus 0 pristine; metadata's is 4 versus 0. Both
superblocks report a clean state, which is not a full filesystem consistency
check. Android has created runtime directories and written native crash reports.

The inspector listed 50 text/protobuf tombstone pairs. Its intentional 8 MiB
extraction budget allowed review of 25 complete, nonempty text tombstones; the
remaining entries are not claimed as reviewed. All 25 report the same
SurfaceFlinger failure. Empty bootstat/ANR/dropbox locations do not negate these
crashes. The 1970 timestamps reflect an unset clock, not an older Android build.

Local evidence stays in ignored
`.work/boot-investigation-20260906/failed-card-evidence/`: `report.json`,
`crash-summary.json`, listings and bounded extracts. These contain userdata and
process memory; do not publish the full capture or tombstones casually.

Representative `/data/tombstones/tombstone_00` is 222,754 bytes, SHA-256
`b4d69af444fb093f3d76325495b872376af1a38c98660da910cfe4829c95ff73`.
It identifies Android 17 build `CP2A.260605.016`, `aosp_rpi5`, userdebug/test keys,
arm64 and kernel `6.18.26-gd03813ae6d7f-v8`, matching the built baseline.

## Failure chain and limits

The persisted SurfaceFlinger logs show:

```text
MESA: Using IMapper 5 API
MESA-EGL: Failed to open any DRM device
MESA-EGL: egl: failed to create dri2 screen
libEGL: eglInitialize(...) failed (EGL_NOT_INITIALIZED)
SurfaceFlinger: no suitable EGLConfig found, trying a simpler query
SurfaceFlinger: no suitable EGLConfig found, giving up
```

SurfaceFlinger aborts with SIGABRT in `SkiaGLRenderEngine::chooseEglConfig` during
render-engine initialization. Repeated process lifetimes of 1–2 seconds and
approximately five-second crash spacing show repeated compositor startup
failure. At least one boot reached Linux, mounted writable Android data, started
native services and loaded Mesa. This does not establish completed Android boot,
HOME, working HDMI, game compatibility, or the absence of intermittent earlier
failures.

The exact pinned [Mesa Android platform implementation](https://github.com/raspberry-vanilla/android_external_mesa3d-rpi/blob/75be2cadc576c3d4b0a6cf411457cb923f216258/src/egl/drivers/dri2/platform_android.c)
iterates the EGL device list and attempts DRM render nodes. The
[device enumeration implementation](https://github.com/raspberry-vanilla/android_external_mesa3d-rpi/blob/75be2cadc576c3d4b0a6cf411457cb923f216258/src/egl/main/egldevice.c)
uses `drmGetDevices2()` and excludes devices without a render node. The three
generic failures match Mesa's hardware, Zink and software retry paths. No
path-specific failed-open or failed-screen-probe message appears in the reviewed
crash tails. The strongest current inference is that Mesa had no enumerated
usable DRM render device. Kernel logs and live device nodes are needed to
distinguish absent registration, deferred/failed probing and enumeration failure.

Two tempting alternatives are not supported by the evidence:

* The earlier missing `libGLES_mesa.so` message is a combined-library lookup.
  This product intentionally packages separate EGL/GLES libraries in the
  [Mesa APEX](https://github.com/raspberry-vanilla/android_external_mesa3d-rpi/blob/75be2cadc576c3d4b0a6cf411457cb923f216258/apex/egl/Android.bp).
  Tombstone mappings prove that `libEGL_mesa.so` and `libgallium_dri.so` loaded.
* Property-access SELinux denials have `permissive=1`; they do not demonstrate
  an enforced GPU-access block. Upstream ueventd grants `/dev/dri/*` mode 0666.

The final EGLConfig assertion is downstream of failed Mesa initialization.
Changing color formats or copying another EGL library is not justified by it.
VC4 and V3D are builtin in the shipped kernel, so an empty module list would not
show that their drivers are absent. The earlier EEPROM/device-tree lead remains
possible for a kernel probe problem, but is not a demonstrated cause.

## Completed kernel evidence test

The separate SD `riffboot_rpi5_diagnostics` userdebug product has been built,
assembled and host-verified; see its [artifact record](../COMPATIBILITY.md#built-diagnostic-artifact-2026-09-06).
To recreate it, use `./scripts/build.sh --diagnostics --jobs 4`. It inherits the same upstream
product and adds a bounded early-boot collector, retaining the original kernel,
DTBs, overlays, boot command line, graphics configuration and source pins.
Keep the original compatibility artifact and failed card intact; use spare media.
Extraction from the completed raw image confirms that all 386 boot files,
including the ramdisk, match the original baseline byte-for-byte. The collector
and init file match the reviewed source; system/vendor/kernel VINTF checks pass.

The collector takes an immediate sample and a delayed sample after native
services start. It records kernel/logcat output, live FDT, DRM nodes/bindings,
deferred probes and relevant boot/graphics state. Userdata retains the evidence;
an SD-specific export writes a new `riffboot-diagnostics` directory on the FAT
boot partition. This avoids a UART, network service or another full-card capture
when export succeeds. A completion marker and checksums distinguish a finished
capture from partial output. The collector is diagnostic-only and must not be
included in release products.

The user returned both samples and the live FDT, with all 26 payload checksums
passing, successful command statuses and no truncation. Collector execution and
FAT export are now observed on that Pi boot. The [new report](2026-09-06-firmware-clocks.md)
records firmware-clock failure and malformed CMA data; the
[completed non-UART test](NON-UART.md#current-test-cma-override) changed only a CMA
boot argument and restored graphics. Proceed to the official-game gate on that
working SD before building the appliance image.
