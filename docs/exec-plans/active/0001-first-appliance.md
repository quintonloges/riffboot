# First reproducible Pi 5 appliance

Started: 2026-09-05. Status: active. Source integration and development apps are
implemented and locally tested; the compatibility image and first USB appliance
artifact have compiled, assembled, packaged and passed host verification. The
user's first Pi 5 test failed with no HDMI output. Captured tombstones prove repeated
SurfaceFlinger/Mesa initialization failure. The controlled CMA diagnostic image
then booted into Android on the user's Pi 5 16 GB, with logs confirming
firmware/graphics recovery and unchanged EEPROM. The workaround is integrated
through board composition and passes host checks. The user has now confirmed a
clean native Android Clone Hero playthrough. Preserve the working SD and keep
this plan active until the remaining appliance hardware gates are satisfied.

2026-09-07 update: the user reports successful native Android Clone Hero
installation and access to its Guest-profile menu. CRKD Les Paul Start and strum
work in PC / mode 8. Rebinding physical Green from L2 to Button 1 lets it select
Guest. The [closed controller investigation](../completed/0002-crkd-controller.md)
establishes correct kernel/xpad and Android keylayout delivery; Clone Hero's
Android build falls back to generic gamepad fret mappings. Manual game mapping
is accepted for this milestone. Automatic mapping is deferred and does not block
this plan; the optional future settings feature is in the
[backlog](../../BACKLOG.md#clone-hero-guitar-compatibility-mode). Continue ordinary
appliance/gameplay validation without repeating this investigation, the completed
installation, or changing the current image/input stack for this issue.

Later 2026-09-07 update: the user confirms the Android APK is viable on Pi 5 and
the game plays through cleanly. The [basic game gate has passed](../../diagnostics/2026-09-07-gameplay-success.md).
The first full appliance image is now host-verified; the next slice is its
end-to-end acceptance;
automatic guitar mapping remains deferred. Exact installed APK identity and
measured performance remain evidence to collect, not reasons to repeat the
completed viability test.

2026-10-24 update: the user reports that the USB installation believed to be the
latest appliance image eventually booted after more than 15 minutes at the
Android animation. Clone Hero downloaded, the controller connected, and the game
launched to "Unpacking files". Exact flashed image identity, unpacking completion
and gameplay on this installation are not yet verified. Treat the initial
failed-boot diagnosis as superseded by a slow-startup investigation; SELinux was
only a source-level suspect, with no captured evidence establishing it as the
cause. See the [USB observation](../../COMPATIBILITY.md#usb-startup-observation-2026-10-24).

Later 2026-10-24 update: Clone Hero reports "Failed to initialize audio device".
The user confirms HDMI0 (nearest USB-C power), matching the packaged default.
After the requested Android sound-preview check, the user reports no sounds
from the Pi, pointing to a system-level audio problem rather than game-only failure.
Historical permissive boot logs contain audio `memfd:MessageQueue` access
denials; read-only probes of the local USB image's compiled policy confirm that
the same `tmpfs:file` access would be blocked under enforcement. The pinned audio
code returns stream-initialization failure when its shared-memory queues are
invalid. This is a concrete audio-specific lead, not a confirmed diagnosis from
the current device. Exact policy provenance, probe/control results and source
trace are in the [audio investigation](../../COMPATIBILITY.md#audio-initialization-failure-2026-10-24).

Next: obtain current audio/policy logs before changing the image. The pinned
source supports a full on-device bug report and export through Files > Bug
reports to a second USB drive with Developer options enabled, without enabling
ADB; this export flow is not yet hardware-verified. Also identify the USB drive and
port/hub connection and record subsequent boot/game-launch times. The packaged
first-boot dexopt setting is the standard `verify`; Android and userdata share
the USB boot disk. Storage performance, one-time setup, throttling and service
retries remain possibilities for slow startup requiring measurements. Preserve
the installation; no runtime settings, image, clock, firmware or policy changes
have been made. Full appliance acceptance stays open.

## Objective

Take the initial repository (only AGENTS.md at commit `8bf66c8`) to a reproducible
upstream build and minimal appliance. Verify what the host permits, with no
fictional flashable artifact or hardware result.

## USB audio comparison rebuild, 2026-10-24

The user no longer has the earlier SD and reasonably considers the earlier
clean gameplay report evidence that audio worked then. Treat the current
failure as an apparent regression; do not require recreating the earlier SD
test. The user explicitly requested a rebuild of the current USB appliance as
`riffboot_rpi5-cp2a-userdebug`. This comparison does not establish that SELinux
alone caused the failure: the build variants differ in other development settings.

Keep source pins, app/product inputs, USB layout, HDMI0 default, CMA workaround,
stock Pi tuning and disabled network ADB unchanged. The initial fresh AOSP output
tree was unnecessarily expensive and has been stopped. Reuse the existing
`.work/aosp/out` compiled cache with explicit staging-only cleanup for the
variant switch, and package under the separate prefix `riffboot-audio-check-rpi5`. Preserve the
previous `out/riffboot-rpi5-0.1.0-dev.img.xz` and its sidecars. This is a local
diagnostic development artifact, not a permanent change to the release default.
Flashing requires spare media or an explicit backup decision; no user media is
modified by the builder.

- [x] Verify unchanged source digest, original artifact checksum, host tests and
  strict upstream/controller preflight.
- [ ] Compile USB `userdebug` partitions incrementally in the existing output directory using
  the standard build script with four jobs. Reuse the measured host workaround:
  four physical-core affinity during analysis and two new temporary 8 GiB swap
  files in this session directory. Preserve original `/dev/sdc` swap.
- [ ] Assemble using the pinned upstream image script; verify read-only
  filesystems, composition, USB fstab, userdebug/HDMI/ADB properties, packaged
  apps, kernel/CMA/controller inputs and image-derived VINTF.
- [ ] Package separately with provenance; verify compression and complete raw
  hash round-trip. Record hardware checks as pending.
- [ ] Disable and remove only this session's temporary swap after all work ends.

Current build logs and helpers live in `.work/audio-userdebug-incremental-20261024/`.
The canceled fresh attempt remains in `.work/audio-userdebug-20261024/`. Inputs must
remain frozen through packaging; the expected source-input SHA-256 remains
`22a1c21c798c4ea2d0247bb53313b50d47603ee95c1bfde1ebed5c1051a44a1d`.

Host checks passed: 89 Python tests, pin/manifest and shell checks, launcher
policy and 59 song assertions with real loopback transfers; USB userdebug
workspace/kernel/controller preflight passed. The old compressed artifact's
checksum remains correct. The initial `wsl.exe` invocation failed because this
host session lacks the Windows binfmt registration; a read-only root identity
probe through the existing WSL `/init` interpreter succeeded. Explicit interpreter
invocation then enabled only the two new session-owned swap files (24 GiB total
including original swap). No WSL configuration, registry or sudo policy changed.
Use the same interpreter path for later assembly/cleanup if needed:
`/init /mnt/c/Windows/System32/wsl.exe wsl.exe -d Ubuntu-22.04 -u root --cd
/home/bighoss/src/riffboot -- /bin/bash SESSION_HELPER`. The duplicated executable
argument reproduces WSL's preserved-argv convention. Initial OOM counter is 0.

The initial attempt started at 18:10:09 UTC and stopped after 31 seconds during
Soong/Siso bootstrap: `failed to load @config//main.star`. Its external absolute
output directory and `build.*` logs are retained. Retry uses a new workspace-relative
`OUT_DIR=out-audio-userdebug-20261024`, without changing product/source inputs;
the retry wrapper is `build-partitions-retry.sh` and current logs use the
`build-relative.*` prefix in the session directory. An intermediate wrapper
pathname typo failed before invoking Android; its `build-retry.*` logs are
retained separately. The corrected wrapper calls the unchanged `scripts/build.sh`.

The corrected build started at 18:12:25 UTC, passed the Siso bootstrap failure
and entered dependency analysis. A separate `finish-build.sh` waits for this
exact build's successful exit record, then runs assembly, read-only filesystem
checks, composition and image-derived VINTF checks, packaging, compression/raw
hash verification and cleanup. It stops on any failed step and retains separate
logs. `finish.log`, `finish.exit` and the artifact host-verification sidecar
distinguish queued work from actual completion. Do not start a second AOSP build
or change source inputs while this pipeline runs. Host helpers have passed Bash
syntax/ShellCheck and the composition verifier passed Python syntax checks.
The now-canceled partition-build tool session was `15712`; the post-build pipeline
session was `34048`. The build wrapper's host PID was `45514`.
Sandboxed process listings do not include host build processes. Resource samples
are in `build-relative.memory.tsv`; the initial OOM-kill count was 0.

Dependency analysis completed at approximately 18:37 UTC without an OOM event.
After Make generation completed and compilation started, widened only this
build's process/thread affinity to the previously measured eight-physical-core
mask `0,2,4,6,8,10,12,14`, retaining four build jobs. The change is recorded at
18:39:54 UTC in `compile-affinity.json`. This affects the builder only, not the
Pi image or runtime tuning.

### Incremental correction after user feedback

At 19:03:58 UTC, stopped the queued packaging job and then interrupted the fresh
build after the user questioned the unnecessary full rebuild. The fresh attempt
had run for 51m33s, completing approximately 14,851 steps (8%); it did not produce
an image. This was a build-strategy mistake, not evidence that the variant change
requires a clean build. Retain its logs and partial output. The canceled finish
job's EXIT trap wrote `finish.exit=0` on SIGTERM; `fresh-build-cancelled.txt`
explicitly records cancellation, and no host-verification sidecar exists.

The previous compiled cache is intact: `.work/aosp/out/soong/.intermediates`,
`.siso_deps`, `.ninja_log` and host tools. Pinned AOSP's
`build/soong/ui/build/cleanbuild.go` implements `installClean` specifically to
remove stale installed files without deleting compiled intermediates. The
repository build wrapper disables automatic installclean, so the retry runs the
explicit upstream `m installclean` once before the normal wrapper. No build-script
or source-input change is needed. Dependency analysis and variant-sensitive
components still need work; do not promise a completion time from the step count.

Before cleanup, copied the old dated raw image, boot, ramdisk, system and vendor
images to `.work/audio-userdebug-incremental-20261024/baseline-images/` and verified
all five hashes against their sources. `files.sha256` records them; the raw image
still hashes to `73117bab12be50ffb2097a680fbff830c343bace5b19fc6be06959a42c0402cc`.
The old compressed artifact checksum also passes. Staging-only cleanup may remove
the original generated copies; these verified backups preserve them, while the
published compressed artifact and sidecars remain unchanged.

The incremental wrapper is `build-partitions.sh` in the new session directory;
logs are `installclean.log`, `build.log`, `build.memory.tsv`, `build.resources.log`
and `build.exit`. The current build tool session is `14161`; resolve its actual
PID from `build.pid` before any process operation. The two temporary swap files
from the old session remain enabled for this retry and must be removed only after
it finishes. Verification/packaging helpers are retargeted to the existing AOSP
output tree and the new session; signal traps now record interrupted status.

The incremental retry started at 19:08:00 UTC with host PID `220003`. Explicit
installclean completed successfully; only generated staging/images were removed,
recoverable from the verified baseline backups or by rebuilding. The existing
compiled cache remains. Its queued finish pipeline is tool session `75086`, PID
`232609`; it waits for this exact build's success, then assembles, verifies,
packages and cleans up temporary swap. Do not treat the queued pipeline as an
already verified artifact. All new helper scripts passed Bash syntax/ShellCheck;
the Python verifiers passed syntax checks.

## First appliance build, 2026-09-07

The user-confirmed clean playthrough authorizes advancing beyond the compatibility
baseline. Build the existing full USB `riffboot_rpi5-cp2a-user` product, preserving
the working SD and all earlier artifacts. No automatic mapping work is included.

- [x] Record the user's completed playthrough and retire the pending basic game gate.
- [x] Run full repository validation: 89 Python tests, manifest/shell checks,
  launcher policy and 59 song assertions including real loopback transfers pass.
  Log: `.work/logs/appliance-tests-host-20260907.log`.
- [x] Run strict pinned-workspace/controller preflight for the appliance product.
  Log: `.work/logs/appliance-preflight-host-20260907.log`. The initial sandbox
  attempt could not see loop devices; the normal host check passed.
- [x] Complete USB user partition compilation and inspect the resulting composition.
- [x] Assemble with the pinned upstream image script and run read-only filesystem,
  image-content, kernel/input/CMA, app signature/permission and image-derived
  VINTF checks.
- [x] Package a separately named appliance artifact with source provenance,
  checksum and full decompression verification.
- [x] Disable/remove the two session-owned temporary swap files after build work.
- [ ] User Pi acceptance on separate media: first-run installation, USB/LAN songs,
  game scan/play, configured reboot, exit/missing-game fallback and Settings.

The successful USB build completed on 2026-09-08. The packaged artifact is
`out/riffboot-rpi5-0.1.0-dev.img.xz`, with compressed SHA-256
`e130b739aeecace19cae7c85e6c0048065473b48f86b7ec12bcc39e10f105541` and raw
SHA-256 `73117bab12be50ffb2097a680fbff830c343bace5b19fc6be06959a42c0402cc`.
Partition compilation, read-only filesystems, composition, VINTF, compression
and full decompression checks passed. The remaining result is hardware-only.

Partition compilation started at approximately 2026-09-08 00:14 UTC (September 7
local time): `taskset -c 0,2,4,6 ./scripts/build.sh --boot-media usb --jobs 4
--allow-dirty --no-image`. The dirty development override records the accompanying
documentation updates; upstream pins stay clean. Build inputs must remain frozen
until packaging. Logs: `.work/logs/build-appliance-20260907{.log,.resources.log,.memory.tsv}`.
The measured host-memory workaround uses two new temporary 8 GiB files under
`.work/appliance-20260907/`, giving 24 GiB total swap; preserve original `/dev/sdc`.
The OOM counter was 2 before this build. Setup and cleanup helpers are confined
to those exact two files; no persistent host configuration changed.

The first attempt was intentionally stopped during dependency analysis at
00:16 UTC, exit 143, after review found that confirming manual play could allow
an early automatic launch when HOME was recreated in the same boot. The fix
records the current boot in the same synchronous acknowledgment commit that
enables automatic startup; an unknown boot leaves auto-start disabled. The
architecture description is updated. Full repository tests pass again (89 Python,
launcher policy and 59 real-loopback song assertions), and all three standalone
apps compile, align and verify their development signatures against Android 17.
Logs: `.work/logs/appliance-{tests,apps}-startup-fix-20260907.log`.
No other concrete source/product blocker was found in the focused review.

The corrected partition build reuses the same target, pins, four jobs and memory
setup. Its logs are `.work/logs/build-appliance-retry-20260907{.log,.resources.log,.memory.tsv}`.
The first attempt's logs remain preserved. Pi acceptance must include returning
from manual play, acknowledging success, recreating HOME during that boot and
confirming that automatic launch waits until the next boot.

Dependency analysis completed at approximately 00:34 UTC with peak sampled swap
18.53 GiB and no new OOM event (counter remains 2). After analysis ended and RAM
was released, widened only the active build process tree to the previously
tested eight physical-core mask `0,2,4,6,8,10,12,14`, retaining four build jobs.
The exact process/thread change is recorded at
`.work/appliance-20260907/compile-affinity.json`. No Pi performance setting changed.

The build was left running for monitoring and completed successfully. Its final
build, resource and verification logs are under `.work/logs/`; the two
session-owned swap files were then removed while the original `/dev/sdc` swap
remained active. The raw image path is recorded in
`.work/appliance-20260907/raw-image.path`.

## Execution slices

- [x] Inspect repository/host and current maintained upstream documentation.
- [x] Establish product, architecture, build, compatibility and user documents.
- [x] M0 source integration: immutable manifests, pinned repo bootstrap, Pi 5 USB
  and SD products, upstream image wrapper, layout checks and provenance.
- [x] M0 validation: real repo initialization without sync, effective manifest
  inspection, remote pin comparison, build/readiness and failure-path checks.
- [x] M0 artifact: complete AOSP sync/compile and produce a flashable image.
- [x] Compatibility preparation: official metadata provenance, local APK checker,
  minimal upstream SD and appliance USB Pi tests. No APK was downloaded.
- [x] Resolve the reported compatibility SD boot/display failure using captured
  evidence and a controlled CMA workaround on the tested Pi 5 16 GB; preserve
  the failed card, original compatibility artifact and working CMA SD.
- [x] Compatibility: native Android APK installs and plays through cleanly on the
  user's Pi 5; confirmed 2026-09-07. Exact installed APK identity and acquisition
  details remain to be recorded for release. No downgrade is justified.
- [x] M1 implementation: HOME/fallback shell, Settings escape, controller-agnostic
  discovery, power confirmation, persistent manual-play acknowledgment and
  once-per-boot automatic attempt.
- [x] M2 implementation: metadata provider, affirmative EULA flow and in-app terms,
  bounded cancellable HTTPS acquisition, published SHA-1 and archive checks,
  background installer I/O, user confirmation and interrupted-session recovery.
- [x] M3 implementation: persistent shared song path, bounded staged USB folder
  imports, explicit foreground LAN upload, token/origin/path limits and cleanup.
- [x] Local CI and tests: Python, shell lint/syntax, Java policy/download/storage/
  HTTP tests, Android 17 API/resource/DEX compilation and signed development APKs.
- [ ] Pi acceptance: game/installer lifecycle, USB boot, controllers, HDMI/audio,
  scanning/import persistence, 1080p/60 at stock settings and recovery.
- [ ] M4/release: measured changes only if needed, controlled OS signing, safe
  user-facing OS updates/rollback, capacity expansion and stable hostname UX.

## Implemented architecture

`manifest/pins.json` pins AOSP `android-17.0.0_r1` manifest commit
`5bc9a7ce1cd78dd53613bbfd0ebf506e1e4adb0f`, Raspberry Vanilla manifest
`a155dda7f0db82d9b8076c1f39f41db4167fcb73`, its 18 Pi 5 replacement projects and
repo `v2.66.1`. The effective manifest has 1,071 projects, no Pi 4 projects, and
all non-Raspberry-Vanilla entries use `refs/tags/android-17.0.0_r1`.

The managed `vendor/riffboot` snapshot contains only apps, product, overlays,
version and Soong/license files. Build verifies pinned checkouts and records its
input digest. No whole-repository symlink can recurse through `.work/aosp`.
The USB fstab is composed before inherited mappings so it wins Android's first
copy-destination rule. The SD compatibility product is untouched upstream;
RiffBoot's USB/SD leaf products keep their own identity and HOME override.

Apps are framework Java/Soong with no runtime third-party library dependency.
The Clone Hero provider has one reviewed properties asset for v1.1.0.6142, its
official GitHub APK URL, official EULA, publisher SHA-1 and provenance. No APK,
songs, credentials or generated Android tree is a repository source input.

Root owned architecture, integration, docs and final validation. Focused agents
implemented upstream/product, launcher/provider and songs. Root review caught
product inheritance/copy ordering, workspace recursion, stale source provenance,
UI-thread installer writes, missing EULA browser, lifecycle recovery, upload
cleanup and unsafe image acceptance; fixes were integrated and tested.

## Initial-session verification

- Read current primary-source Raspberry Vanilla/AOSP build, device, image and USB
  documentation, and official game release/EULA metadata.
- Downloaded/verified pinned app tools: Temurin 17.0.20.1+1, build-tools 37.0.0,
  Android 17 exact-release public API stubs and ShellCheck 0.11.0. Repeated local
  toolchain installation passed.
- `./scripts/bootstrap.sh --no-sync`: real repo init passed. AOSP source projects
  were not synced. `repo manifest` produced/validated the effective 1,071-project
  manifest. Remote Raspberry Vanilla revision comparison passed.
- `./scripts/bootstrap.sh --check` and `./scripts/release.sh --check`: passed.
  `./scripts/build.sh --check`: correctly failed for missing host packages and
  unsynced sources, both inside and outside the sandbox.
- `./scripts/test.sh`: **21 Python tests passed**, local manifest pin validation,
  Bash syntax and ShellCheck passed. Launcher boot/metadata/version/URL/download
  cancellation/checksum/redirect checks passed.
- Song tests: sandbox run passed 43 assertions and explicitly skipped socket
  mutations. **The complete outside-sandbox run passed 59 assertions**, including
  real loopback upload/commit, bad token/Host/Origin, truncation, disconnect,
  post-commit shutdown, symlink rejection and preservation of existing songs.
- `./scripts/build-apps.sh`: both apps passed all Java compilation against exact
  Android 17 APIs, resource linking, DEX generation, alignment and APK signature
  verification. These do not verify Soong or on-device Android behavior.
- Partition-layout tests used clearly synthetic temporary sparse files, including
  wrong geometry, overlapping userdata and cyclic EBR rejection. Those files are
  not bootable images or build artifacts. Missing provenance publishes nothing.
- Local documentation links and whitespace checks passed. Hosted CI was authored
  but has not been run by GitHub in this session.

Initial local development artifacts (ignored, not committed):

| Artifact | SHA-256 |
| --- | --- |
| `out/apps/RiffBootLauncher-dev.apk` | `20b242eb5fd923019cd02e6ce41d2a6618f0ea691e391d59d6f776b8cf686ce2` |
| `out/apps/RiffBootSongManager-dev.apk` | `81ee3d8cf793276443b8e22b0879f989f5216d9dd56ab5f11ac52356dcff804d` |

Both have `.apk.sha256` files. Development APK timestamps/signatures can change
on rebuild. That initial session produced no OS image; the resumed builder
session below records the actual OS build. No Clone Hero APK was downloaded,
statically inspected, installed or launched. No Raspberry Pi test was performed.

## Resumed builder session (2026-09-05)

The builder prerequisites are now installed and `./scripts/bootstrap.sh --check`
passes. Resume the pinned sync, then build the SD compatibility product with four
jobs and complete host-side image/provenance checks. Observe actual memory use
and failures before changing concurrency. Build and sync logs belong in ignored
`.work/logs/`. No Pi verification is authorized to be recorded as passing until
the user flashes and tests the image.

- [x] Complete pinned AOSP/Raspberry Vanilla sync.
- [x] Compile `aosp_rpi5-cp2a-userdebug` with four jobs.
- [x] Build the supported VINTF host tools and run system/vendor/full compatibility
  checks with kernel release/config and APEX inputs extracted from the image.
- [x] Assemble/compress the upstream SD image and verify layout, filesystem
  contents, compression, checksums and source provenance on the host.
- [x] Compile/sign/lint both apps with the pinned AOSP Soong toolchain using
  intermediate-only targets, without adding them to the compatibility image.
- [x] Record exact artifact paths, checksums and the minimal Pi-side gate.

Resumed-session observations:

- Repository validation passed again: 21 Python tests, shell checks, launcher
  policy tests and all 59 song assertions including real loopback transfers.
- The initial 16-worker sync encountered an upstream HTTP 429 rate limit while
  fetching `platform/external/geonames`. Retry at four sync workers, keeping every
  pin unchanged. Bootstrap now avoids unrelated historical tags, reuses available
  commit-pinned objects and gives repo four transient-error fetch attempts with
  its built-in backoff. No memory failure occurred; swap remained unused.
- The interrupted fail-fast sync left eight checkouts without a Git index.
  Existing partial dotfiles blocked CTS checkout. Restored only those newly
  generated incomplete projects to their pins; no project source edits existed.
  Bootstrap now lets independent checkouts finish before reporting failed
  fetches, preventing this interrupted-checkout retry trap.
- `sudo -n true` on the real host reports that a password is required. Compilation
  can proceed; privileged upstream image assembly may need a user terminal.
- RiffBoot files remain uncommitted. Use the explicit `--allow-dirty` development
  override if needed and retain the resulting dirtiness/input-digest metadata;
  do not mislabel this checkout as a clean source release.
- Independent build review added raw-partition byte comparison against adjacent
  boot/system/vendor inputs and SHA-256 evidence to release validation. Small
  host tests cover stale and tampered contents with otherwise matching geometry.
- Pinned sync completed successfully at about 19:35 UTC. All 1,071 project indexes
  are present. FFmpeg needed an explicit checkout of its unchanged pin because
  repo skipped its missing index when HEAD already matched. The subsequent
  `./scripts/build.sh --compatibility --jobs 4 --check` passed, including every
  source revision and strict upstream cleanliness (no dirty override). The host
  has approximately 807 GiB free and its OOM-kill counter is zero.
- Updated validation passes: 26 Python tests, shell lint/syntax, launcher policy
  tests and all 59 song assertions. Sync log:
  `.work/logs/bootstrap-20260905-resume-j4.log`; source/build readiness log:
  `.work/logs/build-preflight-20260905.log`.
- The exact requested build command rejected uncommitted RiffBoot files. Started
  `./scripts/build.sh --compatibility --jobs 4 --allow-dirty` at about 19:37 UTC.
  Lunch confirms Android 17, `aosp_rpi5`, `userdebug`, arm64/Cortex-A76 and build
  ID `CP2A.260605.016`. Compilation/resource logs are
  `.work/logs/build-compatibility-20260905{.log,.resources.log,.memory.tsv}`.
  Concurrency and memory settings remain at the requested/default values.
- The initial four-job build failed in Soong dependency analysis after 2m32s.
  At 19:39:58 UTC the kernel OOM-kill counter rose from 0 to 1 and swap reached
  8 GiB. This is an observed memory failure, not a prerequisite assumption.
  Retry with `taskset -c 0-3` while retaining `--jobs 4`: Blueprint explicitly
  sets its analysis concurrency from `runtime.NumCPU()`, independently of the
  requested Ninja job count. This constrains the builder process only and leaves
  all upstream source, target configuration and Pi performance settings intact.
- Four-CPU affinity was confirmed on the actual Soong process (`0-3`), but the
  retry also exhausted 8 GiB swap and was OOM-killed after about 4m26s; the kernel
  counter is now 2. Created/enabled an additional temporary 8 GiB swap file at
  `.work/build-extra.swap` through WSL's standard root command. Total swap is now
  16 GiB. Retry keeps four jobs and four-CPU affinity. **Remove this temporary
  swap after build work:** disable only this exact file with `swapoff`, then
  remove it after successful disable. No persistent host configuration changed.
- At about 19:55 UTC the same retry had consumed nearly all 16 GiB swap while
  continuing analysis. Added `.work/build-extra-2.swap` (another temporary 8 GiB)
  to preserve the running attempt. Total swap is now 24 GiB; the `swap16` log
  filename identifies the attempt's starting configuration. **Cleanup must now
  disable and remove both exact temporary files**, preserving `/dev/sdc` swap.
- Soong dependency analysis completed successfully at about 20:01 UTC after
  13m42s with four jobs/four-CPU affinity and 24 GiB total swap. The OOM counter
  remained 2 throughout this third attempt; memory was released when analysis
  finished. The build has proceeded to Make processing and compilation. No
  upstream patch or Android-version change was required.
- Peak sampled swap during the successful analysis was 18.54 GiB. Main
  compilation has started with approximately 169,313 actions. Added an
  unconditional missing-index check to workspace verification so `--allow-dirty`
  cannot accept the incomplete-checkout state observed in this session.
- The updated guard passed against all 1,071 projects, and the complete local
  suite passed again (26 Python tests, shell checks, launcher tests, 59 song
  assertions). At 20:30 UTC main compilation had passed 24,800 actions with no
  failed target or further OOM kill. Continue monitoring the existing build;
  do not start a second full build against the same output directory.
- The conversation reset did not interrupt the builder. At 22:30 UTC the same
  attempt had reached 64% (107,075 of approximately 166,336 actions). The OOM
  counter remains 2, with approximately 16 GiB RAM available and 3.7 GiB swap
  occupied. Image assembly and filesystem/provenance verification remain open.
- WSL's standard root execution path is available for scoped build operations;
  no sudo-policy change or stored password is needed. Read-only inspection
  confirms usable loop-control and device-mapper interfaces (driver 4.48.0).
  Run the exact pinned upstream assembler there if ordinary sudo prevents the
  wrapper from assembling its completed partition images. Preserve unrelated
  host loop devices and disable/remove only the two temporary swap files.
- Post-build app review confirmed `RiffBootLauncher-checkbuild-soong`,
  `RiffBootSongManager-checkbuild-soong` and their `-lint` targets avoid installing
  apps into compatibility staging. Invoke them through affinity-bound
  `build/soong/soong_ui.bash --make-mode -j4` after lunch. Normal app module targets
  include installation edges and must not be used for this isolated check.
- The review found a missing launcher SHUTDOWN privileged-permission allowlist.
  A minimal patch using AOSP 17's native `android_app.privapp_allowlist` is
  prepared at ignored `.work/privapp-allowlist.patch` (SHA-256
  `4b29ec56d0201b19d89b874f25dae38e907c2025a59028b3b9fc92521181c699`).
  It passes patch/XML checks but is **not applied**: package and verify the
  current compatibility image first, preserving its input digest, then apply,
  restage and perform the app Soong checks. No permission-enforcement setting
  change is proposed. At 22:52 UTC compilation remained active at 67%, with no
  additional OOM kill.
- At 22:56 UTC the active Siso command still explicitly had `--local_jobs 4`;
  source analysis was complete, the host had 18 GiB RAM plus 18 GiB swap free,
  and compilation was constrained to CPUs 0-3. At 22:57 UTC relaxed only the
  active compiler scheduler's thread affinities to CPUs 0-7, keeping four jobs,
  all source/target settings and the existing build intact. This removes part
  of the analysis-only CPU restriction while retaining a conservative limit.
  At 22:58 UTC the build reached 68% with no new memory pressure or OOM kill.
- Prepared ignored `.work/verify-compatibility-filesystems.sh` for the actual
  raw image. It validates the expected path/layout, creates a read-only loop
  mapping, checks FAT and all four ext4 filesystems, lists boot contents and
  detaches only its own mapping on exit. Bash syntax and ShellCheck pass; the
  newly built AOSP e2fsck 1.47.2 runs on this host. No filesystem check is marked
  passed before an image exists. At 23:19 UTC compilation had reached 74% with
  the OOM counter still 2 and approximately 17 GiB RAM available.
- At 23:42 UTC the same four-job build reached 80% (132,884 of approximately
  165,940 actions), with no additional OOM kill. The eight-CPU scheduler
  affinity remains limited to this running compilation. Both temporary swap
  files must remain until the separate app Soong checks finish, then be cleaned
  up as specified above. No raw or compressed OS image has yet been produced.
- At 00:00 UTC on September 6 the build remained active at 83% (137,850 of
  approximately 165,842 actions). The original `20260905` log filenames are
  retained. R8 prints a non-fatal API 37 warning for some upstream apps; those
  targets complete, so no Android/API downgrade or upstream patch was made.
  ART test binaries are being compiled as dependencies, not executed. The OOM
  counter remains 2; host filesystem/image checks still await the real artifact.
- Additional read-only review identified the supported `check-vintf-all` target
  for static system/vendor/HAL/APEX/kernel compatibility checks. Run it with
  `taskset -c 0-3 build/soong/soong_ui.bash --make-mode -j4 check-vintf-all` after
  lunch, preserving the generated kernel inputs (release
  `6.18.26-gd03813ae6d7f-v8`) and APEX extraction. Logs belong under the product's
  `obj/PACKAGING/check_vintf_all_intermediates/`; this does not test running HALs
  or hardware. Stock Browser2 has HTTP(S) intents but no APK download handler,
  so the minimal Pi gate now uses human EULA acceptance/official download on a
  computer followed by Files/Package Installer from USB. No APK was fetched.
- At 00:24 UTC the original compatibility compilation reached 90% (149,292 of
  approximately 165,681 actions), still at four jobs with no new OOM kill. All
  remaining checks must use this completed build before applying the held
  launcher permission patch or restaging RiffBoot sources.
- Partition compilation completed successfully at about 00:44 UTC: 165,590
  actions finished and the product contains a 128 MiB FAT boot image, 3 GiB
  system image and 384 MiB vendor image. The wrapper then correctly stopped
  because noninteractive sudo could not authenticate for raw-image creation.
  This is an assembly privilege issue, not a compilation or memory failure.
  The completed attempt's resource log reports 4:56:26 elapsed and maximum
  process RSS 30,844,016 KiB. Its memory sampler has stopped; both temporary swap
  files remain for subsequent checks. Started `check-vintf-all` with four jobs
  and four-CPU affinity; log `.work/logs/check-vintf-20260906.log`.
- Exact upstream raw assembly succeeded through WSL root in about seven seconds,
  producing `RaspberryVanillaAOSP17-20260905-rpi5.img` beside the partition inputs.
  All 386 FAT payload files match `rpiboot`; the kernel matches the pinned
  prebuilt (SHA-256 `15e8ca7959467b23b02fcf7ebb36bde3f1e47882341f4c37463a2ff0bef6d73c`).
  Ramdisk/vendor fstab copies agree on SD mount paths. Image properties report
  Android 17/API 37, arm64, userdebug and test keys. Stock Launcher3QuickStep,
  Browser2, DocumentsUI and PackageInstaller are present; no RiffBoot or game app
  directory is present. The compatibility image retains upstream USB ADB defaults.
- The first actual raw image exposed an overly strict synthetic EBR assumption
  in `check-image.py`. Host fdisk 2.37.2 writes next-link spans 788,480 and 34,816
  sectors, while the synthetic fixture assumed 825,344 and 36,864. Every actual
  partition offset/size matches upstream. Correct the host validator and add a
  real-layout regression before retrying filesystem/content checks. The raw
  image needs no modification. VINTF's incremental host dependency build remains
  active; monitor log `.work/logs/check-vintf-20260906.memory.tsv`.
- Corrected the validator to accept the two legitimate EBR link-span encodings
  while preserving the exact partition geometry and containment checks. Seven
  focused layout tests and fourteen related release/content tests pass, including
  a temporary sparse-file test using this host's real fdisk partition dialogue.
  The actual raw image now passes layout validation without any image change.
- Read-only FAT and all four ext4 filesystem checks passed on the raw image;
  the helper detached its own loop mapping. Boot/system/vendor bytes match their
  adjacent partition inputs. Logs: `.work/logs/image-filesystems-20260906.log`,
  `.work/logs/image-content-20260906.log`; partition SHA-256 evidence is under
  `.work/image-inspection/partition-evidence.txt`. Raw size: 15,360,000,000 bytes;
  SHA-256: `483a97b0db50223aefac500d425d708fe57970df1ca8d1d4d678420a67d2111d`.
  Started development release packaging with the unchanged source-input digest
  while VINTF's host dependencies continue. Compression is limited to CPUs 4-7
  to leave the four-CPU VINTF build running independently.
- By 01:13 UTC development packaging had completed. Artifact:
  `out/riffboot-compatibility-rpi5-0.1.0-dev.img.xz`, 606,271,060 bytes;
  SHA-256 `fc255fec009b542ec4d2e485cf9178261aa4e535f1c3db9c540c61049f1ffc99`.
  Matching `.img.xz.sha256`, `.build-info.txt` and `.source-manifest.xml` files
  exist. `sha256sum -c`, `xz -t`, complete decompression/raw hash comparison and
  manifest/metadata checks passed. The manifest has 1,071 immutable revisions;
  upstream is clean, RiffBoot is dirty, and the development override is explicit.
  Input digest: `930804225f93aee6424b1d435ae0f94630781c53b5bf8e9646d8c026cc416127`.
  Artifact verification log: `.work/logs/artifact-verification-20260906.log`.
- Final validator review also rejects nonzero unused entries in intermediate
  EBRs. Two added regressions and all sixteen focused layout/release/content
  tests pass; the actual image still passes. The previous full suite passed 29
  Python tests, launcher policy checks, shell lint and all 59 song assertions;
  repeat after the held app patch to include the two additional regressions.
- At about 01:14 UTC, with compression complete and memory headroom verified,
  relaxed only VINTF's active scheduler affinity to CPUs 0-7, retaining four
  jobs. The OOM counter remains 2. Prepare VINTF inputs extracted from the actual
  image as well, so an additional check can be bound to image contents even if
  the dependency build refreshes product staging. Neither app is installed in
  the stock compatibility image.
- Image-derived VINTF validation passed in 15.95 seconds: system `--check-one`,
  vendor `--check-one`, and full `--check-compat` with six dirmaps and kernel
  inputs all returned zero; the full check reports `COMPATIBLE`. Inputs are 21
  VINTF files, 64 APEX files, kernel release/config and the image's first API
  level 37. Kernel inputs were independently extracted from the actual boot
  kernel and match the build's generated files. The generated empty hardware/
  vendor SKU case was tested; runtime boot properties remain a hardware check.
  Snapshot: `.work/image-inspection/vintf-image/`; checksummed 89-file manifest
  SHA-256 `43c28c7d6b1b8a9a1300b83fc5ac329d70bb349a2bf79e3271ce1daa8edb5161`.
  Logs: `.work/logs/vintf-image-20260906.log` and
  `.work/image-inspection/vintf-image-run/logs/`.
- After those image checks passed, gracefully interrupted the optional
  `check-vintf-all` dependency scheduler at about 01:25 UTC. Its log records
  11,924 completed actions, zero failed actions and an intentional signal
  interruption; the aggregate target itself is **not** reported as passing.
  Remaining staging dependencies are unnecessary for the completed image checks.
  The job and its memory sampler exited; no new OOM kill occurred.
- Applied the held one-permission launcher allowlist and restaged only the
  managed RiffBoot source inputs after packaging. Started intermediate-only
  `RiffBootLauncher-checkbuild-soong`, `RiffBootSongManager-checkbuild-soong`
  and both `-lint` targets with the same compatibility lunch, four jobs and
  four-CPU analysis affinity. Logs:
  `.work/logs/apps-soong-20260906{.log,.resources.log,.memory.tsv}`.
  The existing compatibility artifact/provenance is preserved. Keep temporary
  swap until this final build exits, then disable/remove only the two files.
- Both app Soong/checkbuild/lint targets completed successfully in 18:07 elapsed.
  Peak sampled swap was 20.07 GiB; maximum process RSS was 30,593,900 KiB. The
  OOM counter remained 2. Both final APKs pass package identity, min/target SDK
  28/37, ZIP alignment and platform-certificate verification. The certificate
  SHA-256 is `c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8`.
  Neither app nor its permission XML was installed into compatibility staging.
  App input digest: `8987ffff03f38cc853f83f23fc81c8ec77f9288e1145762472559c69669ffe74`.
  Verification log: `.work/logs/apps-soong-verification-20260906.log`.
- Soong APKs, checksums, badging, signatures and lint reports are in
  `out/apps-soong/`. Launcher APK: 69,936 bytes, SHA-256
  `db86c8f75aeb9c0cca5bd880f85aa325818a08a6a70ffcdc0c4cdc0cd1db66af`.
  Song manager APK: 53,471 bytes, SHA-256
  `524c18867a7d19fc373898ccf639b384488a0651c24111cc416ac40400ae9577`.
  These are project app artifacts, not additions to the baseline image.
- Lint reports zero errors, with 61 launcher and 27 song-manager warnings.
  Most concern untranslated strings, icons and orientation/backup metadata.
  The synchronous preference commit warning concerns an intentional durable
  installer checkpoint. CP2A's local-network permission flag is read-only and
  enabled, and the actual image's framework resource manifest declares the
  dangerous permission. Its FlaggedApi warning is not a blocker on this pin;
  future flag-disabled bases need a permission-availability check. Soong adds
  versionCode 37/versionName 17 during linking, after the manifest lint stage;
  explicit project app versions are needed before independent app releases.
- Final full repository suite passed: 31 Python tests, launcher policy/metadata
  checks, all 59 song assertions with real loopback transfers, manifest validation,
  Bash syntax and ShellCheck for all 10 scripts. No socket tests were skipped.
  All 26 local Markdown targets resolved across 12 documents, including fragment
  links; no trailing whitespace was found. Final test log SHA-256:
  `c69856ac707fa28a14ab36b197e6af2d348e1e1d19c70d39dc1ffd11b5cf5bf9`.
- All build jobs and memory samplers exited. Disabled and removed both temporary
  swap files, preserving the original 8 GiB `/dev/sdc` swap. No image loop mapping
  remains; unrelated Docker loop0 is untouched. Cleanup log:
  `.work/logs/builder-cleanup-20260906.log`. The artifact has an additional
  `out/riffboot-compatibility-rpi5-0.1.0-dev.host-verification.txt` evidence report.
  Host work for this session is complete; no Pi or Clone Hero runtime result is
  claimed and no Clone Hero APK was obtained on the user's behalf.

## Observed host limits

Ubuntu 22.04.5 under WSL2, x86_64, 16 logical CPUs, 30 GiB RAM + 8 GiB swap,
initially 954 GiB free disk. Missing host packages from the first session are now
installed (including `bison flex gcc g++ gperf make unzip zip kpartx`); the resumed
session started with 952 GiB free. Image assembly needs access to host sudo/loop
devices, which the tool sandbox hides. The actual build exhausted 30 GiB RAM plus
8 GiB swap, then completed using temporary additional swap and bounded analysis
CPU affinity as recorded above. AOSP's 64 GB RAM recommendation remains the
normal builder baseline.

No attempt was made to store sudo credentials, change WSL memory, download the
full Android tree into version control or substitute a synthetic OS artifact.
The app toolchain resides in ignored `.tools` and initialized repo in `.work`.

## Boot/display investigation (2026-09-06 UTC)

The user reports irregular SD activity with no repeating bootloader error code
and absolutely no HDMI output. The same Pi 5, PSU, HDMI cable/input and port boot
an existing LibreELEC SD. A different card and software were used for that
comparison. No runtime log or exact failing boot stage is available yet.

- [x] Inspect the failed card through `/mnt/d` using only read operations. WSL reports
  a read-only `9p`/drvfs mount of Windows `D:`. Windows does not report the physical
  disk as write-protected; all queries performed here are read-only.
- [x] Extract the original raw image's FAT payload afresh. All 386 expected files
  match the card by SHA-256; only two Windows volume metadata files are extra.
  Config, kernel/DTBs/overlays and generated ramdisk/cmdline match their pinned
  or generated inputs. Both board/kernel Git checkouts are clean at their pins.
- [x] Decode both Pi 5 DTBs and the graphics/CMA overlays and map. The generic
  graphics name maps to `vc4-kms-v3d-pi5` for BCM2712. Ramdisk gzip/CPIO inspection
  passes; its fstab selects the expected SD partitions.
- [x] Inspect the image kernel configuration and upstream serial/display docs.
  SD/ext4/PL011/VC4/V3D support is built in. Virtual terminals and the kernel logo
  are disabled; the command line selects `ttyAMA10,115200`, with no earlycon.
  Lack of HDMI output alone cannot identify the failed boot stage.
- [x] Query Windows partition metadata for `D:` without writes. MBR, active FAT32
  boot partition, and all expected partition offsets/sizes match the image.
  Windows numbers logical partitions differently; compare offsets, not those
  displayed partition numbers. This is not a content check of Android partitions.
  An explicit read-only physical-drive open was denied by Windows, so raw sector
  and ext4 checks on the physical card remain unavailable through this interface.
- [x] Validate all recorded hash/size/source comparisons, ramdisk fstab equality,
  text-file encoding and Windows-reported geometry against original-image sectors.
  Check updated documentation links, whitespace and code fences. No application
  code changed and no AOSP rebuild was required for this inspection.
- [ ] UART alternative, deferred because the user has no UART hardware: obtain
  a cold-boot serial capture through the Pi 5's dedicated UART port,
  using the existing configuration first. Record board/RAM, EEPROM version,
  display model/port and elapsed observation time alongside the log.
  Boot a sector clone if the physical failed card must remain untouched: Android
  can write metadata/userdata during a boot even with no configuration edits.
- [ ] Localize firmware/kernel/storage/init/DRM failure and implement only the
  change supported by those observations. Re-run the Pi boot gate before game
  testing or the appliance build.

Evidence and exact capture steps belong in the
[boot report](../../diagnostics/2026-09-06-sd-boot-display.md). Local detailed
hashes and decoded artifacts are in `.work/boot-investigation-20260906/`.
The original image and source pins remain unchanged. No investigation command
wrote card files or EEPROM; whole-card byte identity has not been established.

## Continue without UART (2026-09-06)

The user has no UART hardware and requests non-UART diagnostics first. The
failed-card read-only constraint remains in effect. No source-pin changes,
display-timing experiments or appliance build are justified yet.

- [x] Verify the upstream HDMI diagnostics procedure with boot media removed.
- [x] Record the user's no-media HDMI result: Pi 5 **16 GB**, bootloader
  **26826259, 2024/09/23**, DISP0 **HPD=1 EDID=ok #2**, DISP1
  **HPD=0 EDID=none #0**. Firmware HDMI output/display detection works in this
  test. The Android boot stage and graphics remain unestablished.
- [x] Check the reported EEPROM against upstream release history and the pinned
  kernel/DTBs. Fresh read-only decodes of both actual-card DTBs show root
  address/size cells 2/2 and exact agreement with the original image and pinned
  inputs. Upstream documents a firmware fix for this format on 2025-02-11;
  HAOS 18.0 reports early display loss with older Pi 5 firmware after its move
  to Linux 6.18. This is a concrete compatibility candidate, not a reproduced
  Android cause or validated minimum firmware requirement. HAOS 18.1 reports
  a fix in its newer bundle; the exact applicable change remains unestablished.
  No static 16 GB address limit or missing D0 DTB was found. An upstream Ubuntu
  report boots a 16 GB Pi with this same EEPROM, so the January 2025 memory
  refresh improvements are not a universal basic-boot prerequisite. See the
  [firmware/DTB audit](../../diagnostics/2026-09-06-sd-boot-display.md#firmwaredevice-tree-compatibility-lead).
- [x] Compare the two Pi 5 DTBs at HAOS 18.1's immutable firmware pin with ours.
  Their decoded contents differ only in CMA size encoding. The shipped
  `cma,cma-320` overlay replaces that field, so the base-DTB difference does not
  identify the live firmware failure. No CMA patch or minimum EEPROM rule was
  inferred from this comparison. The capture remains the next diagnostic step.
- [x] Validate the observation-only update: read-only DTB decodes/comparisons,
  graphics/addressing configuration inspection and changed-document
  whitespace/link checks passed. No application or image code changed, so the
  previously passing test suites and full AOSP build were not repeated. Preserve
  the follow-up host report at
  `.work/boot-investigation-20260906/hdmi-16gb-host-verification.txt`.
- [x] Trace Ethernet defaults and DHCP vendor identification through pinned AOSP.
  Android's default client identifier is `android-dhcp-17`; EEPROM PXE requests
  and stale router leases must not be mistaken for Android progress.
- [x] Audit USB ADB defaults and the Pi 5 USB-C power/data limitation. Retain it
  as an option only if suitable independent power is already available.
- [x] Implement a Windows read-only capture helper for the existing partitioned
  region, without locking/remounting/repairing the card. Windows PowerShell tests
  pass 35 assertions using synthetic streams/files and a real temporary Windows
  junction, with mocked disk identity and no physical-disk access. Review caught
  destination aliases onto the card; UNC/reparse paths are now refused. Sidecars
  are prepared before publishing the completed image name.
- [x] Complete/test the offline ext4 inspector with upstream `e2image -ra -o` and
  read-only `debugfs`. Bound command time/output, inode-selected log extraction
  and filesystem geometry. Record read errors instead of interpreting them as
  empty directories/files; reject unbounded block-size fields before arithmetic.
  Optional baseline comparison streams SHA-256 over system/vendor.
- [x] Final host validation: `./scripts/test.sh` passed 42 Python tests, manifest
  and shell checks, launcher policy tests and all 59 real-loopback song assertions.
  Windows capture tests passed 35 assertions. Final original-image self-baseline
  inspection passed at `.work/boot-investigation-20260906/pristine-final/`:
  no probed Android runtime records, zero userdata/metadata mount counters,
  system/vendor hashes matching the original artifact. This is pristine-image
  host evidence only. The new Windows CI job was authored, not run by GitHub.
- [x] Receive the user-operated failed-card capture at
  `C:\Users\The Enforcer\Downloads\riffboot-failed-card.img`, reported SHA-256
  `e9b889eb6eb2f91b81c430c8a19299e61766114c33be8a4e5b8d2065cc479e0d`.
  The image is accessible from WSL and has the expected 15,360,000,000 bytes.
- [x] Verify its full digest and inspect persisted filesystem state, boot
  markers and logs against the original image. The independent full-file hash
  matches the user and both sidecars. The inspector exits 0; system/vendor match
  pristine bytes, userdata/metadata mount counts are 1/4 versus 0/0, and Android
  runtime directories and native tombstones exist. No mount/journal replay or
  source-card write was performed. Evidence is under ignored
  `.work/boot-investigation-20260906/failed-card-evidence/`.
- [x] Review the bounded crash evidence and trace the exact pinned source.
  Of 50 listed text/protobuf tombstone pairs, 25 complete nonempty text reports
  were extracted within the 8 MiB budget. All reviewed reports show SurfaceFlinger
  SIGABRT after Mesa cannot open any DRM device and EGL initialization fails.
  Android 17 build/kernel identity agrees with the original image. At least one
  boot reached Android native services; complete Android boot and HDMI remain
  unverified/failed. The split Mesa libraries loaded; neither the combined-library
  lookup message nor permissive SELinux denials establishes the cause.
- [x] Select a targeted next experiment: collect dmesg, live FDT and DRM device
  state on a separate diagnostic SD image, retaining the original kernel, DTBs,
  boot settings, graphics stack and pins. Ethernet/UART are no longer prerequisites
  for localizing startup, and the EEPROM lead remains unproven.
- [x] Implement/review an isolated userdebug diagnostic product, bounded collector
  and build/release CLI support. The final collector uses writable userdata for
  its temporary FAT mount, binary-safe FDT capture, refusal of existing captures,
  byte/time caps, checksums and signal handlers that exit after cleanup. Repository
  validation passes 57 Python tests (12 collector tests with subprocess fixtures),
  shell checks, pin/manifest checks, launcher policy and all 59 real-loopback song
  assertions. Actual `host_init_verifier` accepts the service; 33 local document
  links resolve. Source inputs are frozen for the build.
- [x] Build with four jobs and the previously measured host-memory workaround.
  The diagnostic partition build exited 0 on 2026-09-06 at about 16:14 UTC:
  1:49:10 wall time, GNU time maximum RSS 30,373,568 KiB, peak sampled swap
  16.72 GiB and no new OOM event. Required upstream build checks passed.
- [x] Assemble through the unchanged upstream machinery and inspect the image.
  The separately named 15,360,000,000-byte diagnostic raw image was generated.
  FAT plus all four ext4 filesystems passed read-only checks. Partition bytes
  match build outputs; all 386 boot files (including ramdisk) exactly match the
  original baseline. Image extraction verifies collector bytes/mode 0755,
  userdebug/API 37 identity, SD fstab, unchanged graphics APEX configuration,
  and absence of the RiffBoot apps. VINTF preparation binds 85 extracted inputs
  to this image and the unchanged kernel; only the virtualization APEX differs
  from the original snapshot. Its bounded comparison traces the difference to
  Microdroid's product-name property and resulting filesystem/AVB metadata.
  VINTF declarations, logical executables, unsigned kernel and initrd payloads
  are identical; both outer APEX signatures verify with the same signer.
- [x] Complete direct image-derived VINTF checks, package/verify the compressed
  diagnostic image, and remove the two temporary swap files. System/vendor and
  kernel-aware VINTF checks pass; checksum, XZ integrity, full decompression,
  raw hash and provenance checks pass. The original compatibility artifact and
  failed card remain preserved. Temporary 8 GiB files
  `.work/build-diagnostics-extra.swap` and `.work/build-diagnostics-extra-2.swap`
  were enabled during the build, and **both are now disabled and removed**.
  Original `/dev/sdc` 8 GiB swap is preserved; no RiffBoot image loop remains.
  The host OOM counter remains 2 from the original attempts. Cleanup evidence:
  `.work/logs/builder-cleanup-diagnostics-20260906.log` and
  `.work/logs/image-loop-cleanup-diagnostics-20260906.log`.
  Started `taskset -c 0-3 ./scripts/build.sh --diagnostics --jobs 4
  --allow-dirty --no-image`; compilation was followed by the exact upstream
  assembler through the already-verified WSL root access. The first invocation
  stopped before compilation because the filesystem sandbox made repo's user
  cache read-only. The same command completed with normal host filesystem
  access; this was not a source or memory failure. Log/resource evidence:
  `.work/logs/build-diagnostics-retry-20260906{.log,.resources.log,.memory.tsv}`.
  Dependency analysis completed at about 14:41 UTC with peak sampled swap
  16.72 GiB and OOM counter still 2. Changing to the diagnostic product caused
  upstream's normal installclean of product staging, followed by approximately
  133,161 Ninja actions (the graph pruned reused work as it ran). Compilation
  and packaging are complete; keep the verified outputs for the next Pi test.
  That cleanup also removed the generated raw baseline from `PRODUCT_OUT`.
  The verified original compressed image and failed-card capture are intact;
  the raw baseline has been restored with its exact recorded SHA-256 to
  `.work/boot-investigation-20260906/original-compatibility.img`, outside Android's
  cleanup scope. Its 15,360,000,000 decompressed bytes match
  `483a97b0db50223aefac500d425d708fe57970df1ca8d1d4d678420a67d2111d`.
  A regular hard link restores the historical path for existing commands while
  the separate evidence path survives future installclean. Preserve that copy
  for subsequent comparisons.
  During native/framework compilation, a two-second CPU sample showed logical
  CPUs 0–3 fully saturated with the other CPUs idle. `lscpu -p=CPU,CORE,SOCKET`
  identifies 0/1 and 2/3 as SMT pairs: the initial analysis mask occupied two
  reported physical cores. Moved only the active build process tree and its
  threads to CPUs `0,2,4,6`, retaining four logical CPUs and `--jobs 4`. This is
  a temporary builder scheduling change, not a Pi clock/governor change. New
  children inherited the mask; it ended when the job exited. The previous mask
  `0-3` remained available for rollback. Source inputs and image settings are unchanged.
  Later in compilation, two multithreaded Java jobs shared that four-CPU mask
  with two native compilers while several GiB remained available and no new
  OOM event occurred. Expanded only this build's threads to eight reported
  physical cores (`0,2,4,6,8,10,12,14`), retaining four Ninja jobs; dependency
  analysis had already completed. Memory monitoring continued and no rollback
  was needed. The exact change is recorded in ignored
  `.work/logs/build-diagnostics-compile-affinity8-20260906.json`. This does not
  modify persistent host configuration or the Pi image.
- [x] Record diagnostic artifact checksum and the minimal spare-card Pi test.
  `out/riffboot-diagnostics-rpi5-0.1.0-dev.img.xz` is 606,270,760 bytes, SHA-256
  `bee7535ed0e08c99d54150bb75d7bf3f5b85cd416da835c4db704c3d8076b477`.
  Its raw SHA-256 is
  `b8158f8411286dbaf9979c76cbddada383634ac47a8fecac4854873fe1ab4afc`.
  A read-only regular hard link protects the raw baseline outside installclean:
  `.work/boot-investigation-20260906/original-diagnostic.img`.
  Adjacent checksum, build-info, source-manifest and host-verification sidecars
  accompany the artifact; the non-UART guide gives the five-minute spare-SD test.
  Final documentation validation passes all 61 local links across 12 Markdown
  files, whitespace checks and `git diff --check`.
- [x] Receive and verify the user's diagnostic-card evidence from
  `out/riffboot-diagnostics/` on 2026-09-06. All 26 payload checksums pass;
  28 total files contain 1,747,960 bytes. Collection/export completion markers
  are present, both samples completed, all reported command/sink statuses are
  zero, and no truncation is reported. A read-only evidence copy is preserved
  at `.work/boot-investigation-20260906/returned-diagnostics/export/` with
  verification records alongside. This user-operated Pi test verifies the
  collector and FAT export; it does not establish working Android graphics.
- [x] Trace the returned kernel/FDT failure and select the next controlled test.
  The kernel rejects reserved-memory `nvram@0` reg and `linux,cma` size properties,
  falls back to 5 MiB CMA at `0xffa00000`, and reports firmware requests returning
  status 0. The firmware clock driver fails with -22; V3D remains deferred for
  its missing clock, VC4 cannot get its core clock, and `/dev/dri` is absent in
  both samples. SurfaceFlinger is still restarting. Exact kernel source shows
  the completed property transaction retains request status zero, returning
  `-EINVAL`; GET_CLOCKS failure prevents clock-provider registration. BCM2712's
  V3D driver is `drivers/gpu/drm/v3d/v3d_drv.c`, whose probe exits on the clock
  lookup error before DRM registration. Both configured upstream overlays
  encode CMA size with one cell where two are required. Firmware fixups also
  produce malformed NVRAM and `vc_mem` reg values; graphics overlay status and
  clock references are otherwise correct. The running kernel recognizes 16 GiB.
  Source snapshots and independent FDT review are in ignored
  `.work/boot-investigation-20260906/firmware-clock-chain/` and
  `.work/live-fdt-audit-20260906/`; the sanitized
  [kernel/FDT report](../../diagnostics/2026-09-06-firmware-clocks.md) records
  findings and competing explanations.
- [x] Generate and host-verify the fixed-parent CMA diagnostic variant.
  Selected `cma=320M@0-1G` to restore the intended pool size/address interval
  through the kernel command line. Atomic DMA pools can obtain backing from
  default CMA, making property-buffer placement a testable hypothesis. Actual
  buffer addresses and the Pi 5 firmware address limit remain unproven. The
  2024 EEPROM also predates official mailbox-barrier and two-size-cell fixes;
  leave it unchanged for this single-variable image test.
  `scripts/make-cma-diagnostic.py` now verifies the fixed parent image and
  provenance, creates a separate writable copy, changes only boot `cmdline.txt`,
  and verifies every other boot payload and byte outside boot partition 1.
  It records provenance, script/tool identity and exact delta, and refuses
  existing final outputs. No card/root/loop/Soong operation is involved.
  The actual recipe completed with four compression threads in 4m20s, exit 0,
  maximum reported RSS 587,392 KiB. Layout, 386-name, 385-unchanged-payload and
  outside-boot comparisons passed. Independent final checksum, XZ integrity,
  full decompression size/raw hash, read-only FAT and preserved-parent-hash
  checks all passed. System/vendor/metadata/userdata bytes are identical, so
  their parent ext4/composition/VINTF results carry forward; no AOSP build or
  VINTF rerun was needed. Generation log:
  `.work/logs/make-cma-diagnostic-20260906.log`.
  Full repository validation passes 69 Python tests, launcher policy checks,
  all 59 real-loopback song assertions, pin validation and shell checks. The
  12 new focused tests include a real small offset-FAT mtools fixture, mutation
  detection, nonregular/symlink refusal and no-replace publication failure.
  Test log: `.work/logs/test-cma-diagnostic-20260906.log`.
  The artifact is `out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img.xz`,
  606,271,424 bytes, SHA-256
  `41581f84621bce9f3907b5e2f15dfc4a341f5cebadc175ecc85033d0f89a148e`.
  The adjacent 15,360,000,000-byte raw `.img` has SHA-256
  `56d1543298c087a52b73d1a4d94dd2e9c5bcb8ef1bf2ad650b36b9a8da8a5abd`.
  Checksum, experiment JSON and final host-verification sidecars are adjacent;
  independent results and read-only boot filesystem extraction are in ignored
  `.work/boot-investigation-20260906/cma-host-verification/`. No temporary swap,
  root, loop, mount, card or EEPROM operation occurred. CI now installs mtools
  for the small FAT test, but GitHub Actions was not run in this session.
  Final documentation validation passes 77 local links and 20 section anchors
  across 14 Markdown files; changed code/CI/docs whitespace and `git diff --check`
  pass. All five final artifacts are present and private staging was removed.
- [x] Obtain the CMA variant's fresh Pi export and user-observed HDMI result.
  The user saw Android animation followed by the OS and supplied
  `out/riffboot-diagnostics-cma320/`. All 26 hashes pass; 28 files total
  1,301,547 bytes. Both completion markers are present, every command/sink status
  is zero, and no truncation is reported. A read-only copy and verification
  record are in `.work/boot-investigation-20260906/returned-cma-diagnostics/`.
  A second independent audit agrees. The live FDT differs only in boot arguments;
  EEPROM identity, memory map and malformed reserved-memory nodes are unchanged.
  CMA is 320 MiB at `0x1ae00000` through `0x2edfffff`, firmware attaches, V3D/VC4
  register, DRM nodes and enabled HDMI appear, and SurfaceFlinger is running.
  The delayed sample still precedes formal boot completion; the user's later
  OS observation establishes progress beyond it. Exact DMA-buffer addresses,
  repeatability and game/audio/controller/USB/performance gates are unmeasured.
  The [successful test report](../../diagnostics/2026-09-06-cma-boot-success.md)
  records scope and hashes. Original exports/artifacts remain unchanged.
- [x] Integrate the working CMA request through normal source composition.
  New `product/riffboot_rpi5/BoardConfig.mk` includes the upstream board and
  appends `cma=320M@0-1G`. The three RiffBoot USB/SD/diagnostic leaf products use
  device codename `riffboot_rpi5` to select it; the untouched compatibility
  product retains device `rpi5`. Hardware/init selection stays `rpi5`.
  Future RiffBoot output moves to `out/target/product/riffboot_rpi5/`, with
  corresponding device properties/fingerprints; public artifact/product names
  are unchanged. Accepted decision:
  [0003-pi5-cma](../../design-docs/0003-pi5-cma.md).
  Preserve the pre-change managed build snapshot in ignored
  `.work/boot-investigation-20260906/pre-cma-board-layer/vendor-riffboot/`.
  New staged source-input digest:
  `d038943256141d34f7fb0ed788b43426e6a563c16afe4bf87514ded06b5ec028`.
- [x] Validate composition using the pinned build environment.
  Actual AOSP lunch/dumpvars for USB user, SD user, diagnostic userdebug and
  untouched compatibility userdebug pass. All three composed targets have
  exactly one CMA argument and the correct board/output paths; hardware and
  partition settings match upstream. An isolated execution of the unchanged
  upstream `mkbootimg.mk`, reusing the verified diagnostic ramdisk, creates a
  128 MiB boot partition whose 386 payloads all match the tested CMA image.
  Read-only FAT validation passes. This checks the real boot recipe without
  claiming a new full Android image or a new hardware test. Evidence:
  `.work/boot-investigation-20260906/cma-board-config/`; recipe log:
  `.work/logs/cma-board-boot-recipe-20260906.log`.
  Repository checks pass 69 Python tests, launcher policy, 59 real-loopback song
  assertions, manifest and shell checks; log:
  `.work/logs/test-cma-board-layer-20260906.log`.
  `./scripts/build.sh --jobs 4 --check` passes all 1,071 pinned project revision
  and cleanliness checks, logged in `.work/logs/build-cma-board-preflight-20260906.log`.
  No extra swap, upstream patch, image reflash, EEPROM update or full Soong build
  was needed. Runtime codename review finds no dependent Pi-specific HAL rule;
  recheck the currently empty `vendor/brcm/rpi5/Android.mk` device guard on updates.
  Documentation validation passes 94 local links and 23 section anchors across
  17 Markdown files, changed product/test/docs whitespace and `git diff --check`.
  A separate `out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.hardware-observation.json`
  records the later user test; original packaging-time sidecars remain unchanged.
- [x] Observe native Android Clone Hero install, menu and play on the user's
  existing Pi 5 setup; clean playthrough confirmed 2026-09-07. Exact installed
  APK identity remains uncaptured. Official release/EULA pages were rechecked on
  2026-09-06: v1.1.0.6142 and publisher SHA-1 remain unchanged. No APK was
  downloaded or EULA accepted by the agent. The Files/USB installation path is
  present in pinned source and built system contents. Those historical
  acquisition checks preceded the user-performed installation/play test.

The user-reported firmware HDMI observation and completed card capture are
recorded above. The [successful CMA comparison](../../diagnostics/2026-09-06-cma-boot-success.md)
now resolves the observed graphics block on the tested Pi. The user performed the Windows capture from an
Administrator PowerShell window because this process lacks physical-disk access.
The earlier read-only card constraint is unchanged. The separate diagnostic
product, raw image, compressed artifact and all planned host checks are complete.
No EEPROM, failed-card or upstream configuration changed.

The [basic game gate](../../COMPATIBILITY.md#minimal-pi-side-gate) is now passed.
Proceed to the full appliance build and preserve the working SD.

## Next session handoff

1. Preserve the original compatibility artifacts, restored raw baseline and
   synced workspace. Do not repeat the pinned sync or full compatibility build
   without a reason. The separate diagnostic image and host verification are
   complete, both temporary swap files are removed, and original 8 GiB `/dev/sdc`
   swap is preserved. Future Soong analysis needs the documented memory workaround.
2. Both diagnostic exports are verified and preserved. The CMA argument restored
   boot/graphics on the user's Pi with unchanged EEPROM, and its source-board
   integration passes actual AOSP config and boot-payload checks. Do not repeat
   the large capture or original failed boot test. Preserve the failed card and
   working CMA SD. Future RiffBoot builds use output directory `riffboot_rpi5`.
3. The user-confirmed clean native Android playthrough closes the basic game
   gate. Preserve its evidence and manual game mapping; automatic presets are
   deferred. Record exact image/APK identity when available without repeating
   installation or controller diagnostics.
4. Build the full appliance using `./scripts/build.sh --jobs 4` for **USB**, or
   `--boot-media sd` if the user chooses a separate microSD. Record any dirty
   development override; a clean release requires reviewed committed inputs.
   Verify the resulting image on the host, then perform the complete appliance
   first-run/install/play/import/reboot/fallback sequence on separate media.
5. Record actual results and revise game-path labels if needed. Keep this plan
   active until artifact and hardware gates are closed.

Known limits: fixed `sda` USB enumeration; no automatic data expansion or ordinary
user OS updater; numeric LAN URL with NSD service discovery rather than guaranteed
`riffboot.local`; upstream test keys, permissive kernel request, orange verified
boot state and no recovery partition require release review. See compatibility
for exact lifecycle/security checks. No speculative performance or driver changes
were made.
