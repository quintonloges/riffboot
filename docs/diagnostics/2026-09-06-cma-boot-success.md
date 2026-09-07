# CMA override restores graphics on the reported Pi 5

Recorded 2026-09-06 from the user's second diagnostic export and direct report:
the Pi displayed the Android boot animation, then reached the Android OS.
This closes the initial boot/display investigation for this tested configuration.
Clone Hero installation, play, audio, controllers, USB boot, repeated cold boots
and sustained 1080p/60 remain separate hardware gates.

## Exact configuration and evidence

The tested device is the same Raspberry Pi 5 **16 GB**, SD media and HDMI setup
as the failed baseline. The image is
`riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz`, SHA-256
`41581f84621bce9f3907b5e2f15dfc4a341f5cebadc175ecc85033d0f89a148e`.
Its previously verified raw SHA-256 is
`56d1543298c087a52b73d1a4d94dd2e9c5bcb8ef1bf2ad650b36b9a8da8a5abd`.
The [construction record](2026-09-06-firmware-clocks.md#prepared-image-and-host-verification)
establishes that its only boot-payload change is the added command-line argument
`cma=320M@0-1G`; every byte outside boot partition 1 is unchanged.

The user returned `out/riffboot-diagnostics-cma320/`. It contains 28 regular
files totaling 1,301,547 bytes. All 26 payload SHA-256 entries pass, both completion
markers are present, all 44 command/sink statuses are zero, and none of the 22
bounded text captures reports truncation. The live FDT is also complete.

| Evidence | SHA-256 |
| --- | --- |
| New export `SHA256SUMS` | `0b028646496b8f8177257b0a552628a7b84d570b29ebc4e3633c6d715d0a3ea9` |
| New live FDT, 80,463 bytes | `8f7a199ec9b900605de753efd46d4d22f473aa21e144c0a9dfa4baf65bd59144` |
| Previous live FDT, 80,447 bytes | `4deba79c9aedff807edd123283771f655e1990d62e5fd5314ebb3cc1af1973e4` |

A read-only copy and verification record are preserved under ignored
`.work/boot-investigation-20260906/returned-cma-diagnostics/`. Independent
kernel/FDT analysis is in `.work/boot-investigation-20260906/cma-pi-analysis/`.
Full logs and decoded trees remain private because they contain device identifiers.
No card, EEPROM or source image was modified during this analysis.

## Before and after

| Check | Previous diagnostic boot | CMA diagnostic boot |
| --- | --- | --- |
| Default CMA reservation | Kernel reports 5 MiB at `0xffa00000` | 320 MiB at `0x1ae00000`, ending before `0x2ee00000` |
| Reported `CmaTotal` | 6,144 kB after allocator alignment | 327,680 kB |
| Firmware property replies | Repeated status zero; clock probe fails `-22` | Firmware positively attaches; no corresponding reply/clock errors |
| V3D/VC4 | Missing clocks prevent probe completion | Both register and bind successfully |
| DRM device nodes | No `/dev/dri` | `card0`, `card1`, `renderD128` in both samples |
| HDMI-A-1 | No usable DRM connector | Connected and enabled; 1920×1080 is listed |
| Deferred devices | V3D and others remain pending | Both captured lists empty |
| SurfaceFlinger | Repeated Mesa/DRM/EGL failure; restarting | V3D renderer initializes; running in delayed sample |
| User observation | No HDMI output | Android animation, then Android OS |

The new reservation lies wholly below 1 GiB, as requested. The decoded live FDT
diff changes only `/chosen/bootargs`; all hardware nodes and other properties
are identical. Both samples contain exactly one CMA override. The same
2024-09-23 firmware attaches, and its EEPROM identity is unchanged.

The old malformed one-cell CMA size and three-cell NVRAM/`vc_mem` properties
remain. DTC warning output is identical, and Linux still prints the two
reserved-memory warnings before making the successful command-line reservation.
Their continued presence did not prevent this boot.

The positive firmware identification and V3D/VC4 bindings corroborate recovery
of the firmware-clock path; this conclusion does not rely only on absent errors.
The delayed log identifies the Broadcom V3D renderer, starts the composer/display,
and has none of the previous Mesa DRM-open or EGLConfig failures.

## What this establishes

The tested CMA override was sufficient to restore the observed firmware/graphics
path and reach the Android desktop on this Pi without an EEPROM change. It is a
working boot workaround for this configuration. The command requests the same
320 MiB size and sub-1-GiB interval already intended by upstream's overlays.
It is not an overclock, governor change or claimed frame-rate improvement.

The comparison strongly supports CMA allocation in the causal path. It does not
separate the effects of pool size from location, and the capture does not reveal
firmware-buffer or atomic-DMA-pool physical addresses. The precise mechanism
described in the [previous report](2026-09-06-firmware-clocks.md) remains a
source-supported explanation rather than a directly measured address fault.
An EEPROM update is not a prerequisite for this demonstrated success.

The collector's delayed sample still has boot animation running and an empty
`sys.boot_completed` value. It establishes working graphics during that bounded
startup window; the user's later desktop observation establishes progress beyond
it. The clock changes from an unset 1970 value during capture, so wall-clock
timestamps must not be treated as a reliable boot-duration measurement.

One successful boot does not establish repeatability, HDMI audio, Bluetooth,
game/controller behavior, USB boot or sustained frame pacing. Preserve this
working SD and both diagnostic exports; use the existing Android installation
for the [official-game gate](../COMPATIBILITY.md#minimal-pi-side-gate). No reflash
is needed to begin that test.

The subsequent [board composition](../design-docs/0003-pi5-cma.md) carries this
argument into future RiffBoot USB/SD/diagnostic source builds. Actual AOSP config
evaluation and an isolated upstream boot-recipe run pass; its 386 boot payloads
match this tested image. The device codename changes to `riffboot_rpi5` for
future builds, so those full images still need their own acceptance run.
The adjacent `.hardware-observation.json` records this user test separately from
the original image's immutable packaging-time host reports.
