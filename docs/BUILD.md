# Build and validation

RiffBoot has pinned source/build integration and locally compiled applications.
The full AOSP compatibility partition build, upstream raw-image assembly and
compressed development artifact have completed on this host. Filesystem,
partition-content, compression, provenance and image-derived VINTF checks pass.
Both apps also passed Soong compilation, platform signing and lint with zero
errors. The user's first Pi 5 test failed with no HDMI output; a controlled
CMA command-line override subsequently restored graphics and booted Android on
that Pi 5 16 GB. See the [hardware result](diagnostics/2026-09-06-cma-boot-success.md)
and
[COMPATIBILITY.md](COMPATIBILITY.md) for the release gates.
The user subsequently confirmed a clean native Android Clone Hero playthrough
on 2026-09-07. The basic game gate is passed, and the first USB appliance
artifact is now packaged; Pi 5 appliance acceptance remains open. See
[the gameplay record](diagnostics/2026-09-07-gameplay-success.md).

## Builder requirements

Use x86_64 Linux, preferably Ubuntu 22.04 on a native Linux filesystem. Plan for
at least 400 GB initially free disk (approximately 250 GB source plus 150 GB
build output) and 64 GB RAM. Keep extra space for images and releases. The
scripts report available capacity; their low-memory override is a development
experiment, not proof that a smaller host can complete Android 17. See
[AOSP's requirements](https://source.android.com/docs/setup/start/requirements)
and [Raspberry Vanilla's instructions](https://github.com/raspberry-vanilla/android_local_manifest/tree/android-17.0).

Initial bootstrap checks for approximately 400 GiB free; a build or already
populated workspace checks for 150 GiB free, rather than charging source space
twice. These are capacity estimates, not a substitute for monitoring the host.

Sync fetches only the selected release refs, reuses already present commit pins,
and retries transient fetch failures with repo's bounded backoff. If the server
still returns HTTP 429, rerun `./scripts/bootstrap.sh --jobs 4` after the failed
sync has exited. Completed downloads are reused; do not delete the workspace.
Sync lets independent checkouts finish before returning a fetch failure, avoiding
partially written checkouts caused by aborting all workers mid-checkout.
Build verification rejects a missing project Git index even with `--allow-dirty`;
an interrupted checkout is not a complete set of development inputs.

On Ubuntu 22.04, install prerequisites once as an administrator:

```sh
sudo apt-get update
sudo apt-get install git-core gnupg flex bison build-essential zip curl \
  zlib1g-dev libc6-dev-i386 x11proto-core-dev libx11-dev lib32z1-dev \
  libgl1-mesa-dev libxml2-utils xsltproc unzip fontconfig bc gperf \
  dosfstools e2fsprogs fdisk kpartx mtools rsync xz-utils
```

Bootstrap downloads a checksum-pinned official `repo` launcher into
`.work/tools/`. AOSP supplies its own Java/compiler prebuilts after sync.
Raw-image creation uses upstream `rpi5-mkimg.sh`, `sudo`, loop devices and device
mapper. Run it from a terminal where you can satisfy the system's sudo prompt;
no script changes sudo policy or stores a password. WSL2 can expose loop devices,
but its configuration and image-tool privileges must be checked.

For a no-HDMI boot failure, use the [non-UART diagnostics](diagnostics/NON-UART.md)
before rebuilding. `scripts/capture-sd.ps1` captures the existing card using
Windows read-only physical-disk access; its destination must be a regular local
Windows folder, with space for 15.36 GB. `scripts/inspect-boot-evidence.py` inspects
the resulting regular image file on Linux with upstream `e2image`/`debugfs` from
the AOSP host output or installed `e2fsprogs`. It mounts nothing, replays no
journal and preserves its inputs. The output directory must be new; allow at
least 11.65 GB free temporary space conservatively, although sparse copies of
the pristine filesystems consume only a few MiB. Tool overrides are `--e2image`
and `--debugfs`. Exact capture/inspection commands and evidence limits are in
the diagnostic guide.

The Windows capture unit checks run with
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File tests/windows/capture-sd.Tests.ps1`.
They use synthetic streams/files and a temporary junction, require no admin
rights and access no physical disks. A small Windows CI job is configured for these checks;
the AOSP image continues to require a provisioned Linux builder.

On the measured 30 GiB WSL2 host, four build jobs still exhausted the original
8 GiB swap during Soong analysis. Analysis uses CPU-count concurrency separately
from the requested compilation job count. After those observed failures, the
successful attempt used four-CPU affinity and 24 GiB total swap; peak sampled
swap was 18.54 GiB for the image and 20.07 GiB for the later app Soong analysis.
This is a measured development workaround, not a replacement
for the recommended builder budget. If the same failure is observed, provision
adequate swap and constrain analysis with, for example:

```sh
taskset -c 0-3 ./scripts/build.sh --compatibility --jobs 4
```

Temporary swap must be disabled and removed after all build processes finish.
Changing builder affinity or swap does not alter Pi clocks, governors or image
configuration. Preserve completed source/build outputs when retrying.
Check `lscpu -p=CPU,CORE,SOCKET` before choosing a mask. This WSL host exposes
adjacent SMT pairs: `0-3` occupies two reported cores, while `0,2,4,6` occupies
four. The diagnostic build first moved to the latter after observing full
saturation of the two-core mask during compilation. Once dependency analysis
had completed, two multithreaded Java jobs were sharing those CPUs with native
compilers while memory remained available. Compilation then used eight reported
cores (`0,2,4,6,8,10,12,14`), still with four build jobs and memory monitoring.
These were temporary process/thread affinity changes; the earlier four-core
mask remained the rollback. Choose masks valid for the actual host; these are
not universal CPU lists or a substitute for measuring memory pressure.

## Bootstrap and first image

```sh
./scripts/bootstrap.sh --check
./scripts/bootstrap.sh
./scripts/build.sh --compatibility --jobs 4
```

The compatibility target is **upstream `aosp_rpi5-cp2a-userdebug` on SD media**,
without RiffBoot apps in its product. It is the first game-install/launch gate.
`--compatibility` rejects contradictory USB or `user` selections. Flash this
artifact to a spare microSD card and follow [COMPATIBILITY.md](COMPATIBILITY.md).

For boot diagnosis, a separate build uses the upstream graphics stack, the
tested CMA board workaround and automatic offline log capture:

```sh
./scripts/build.sh --diagnostics --jobs 4
```

This selects `riffboot_rpi5_diagnostics-cp2a-userdebug` and produces
`out/riffboot-diagnostics-rpi5-0.1.0-dev.img.xz` with the usual checksum/provenance
sidecars. It rejects `--compatibility`, `--variant user` and `--boot-media usb`.
Use spare SD media and the [non-UART test procedure](diagnostics/NON-UART.md).
It is a diagnostic development image, not an appliance. The existing
collector-only 2026-09-06 artifact predates board integration and is preserved as
the failed reference; its separately named CMA derivative is the one tested
successfully. The original four-job diagnostic build and upstream assembly completed;
filesystem, composition, VINTF, provenance, checksum and full decompression
checks passed. See the [diagnostic artifact record](COMPATIBILITY.md#built-diagnostic-artifact-2026-09-06).
The user's first diagnostic boot exported the firmware-clock/CMA failure.
The later [CMA experiment](#cma-diagnostic-experiment) reused that verified raw
image and booted successfully. Future diagnostic source builds use the board
wrapper directly; preserve the historical artifacts rather than overwriting them.

The basic game gate has passed on the user's Pi. Build or reproduce the USB
appliance with:

```sh
./scripts/build.sh --jobs 4
```

The default appliance is `riffboot_rpi5-cp2a-user` for **USB mass-storage boot**.
It inherits the Pi 5 board/HAL configuration, replaces HOME with RiffBoot, keeps
Settings and provisioning, packages both apps, and disables TCP ADB defaults.
For SD media use `./scripts/build.sh --boot-media sd --jobs 4`.

The workspace defaults to ignored `.work/aosp/`. Set `RIFFBOOT_WORKSPACE` or pass
`--workspace /path/to/aosp` consistently to bootstrap/build/release to use another
location. It cannot contain this source checkout. Only bounded project build
inputs are copied into a marked `vendor/riffboot/` directory; host tools, Git
metadata and the AOSP workspace cannot recurse into that copy. Build refreshes
the owned copy and refuses an existing unowned vendor directory.

Partition builds always use AOSP's normal incremental Soong/Ninja path. The
wrapper sets `DISABLE_AUTO_INSTALLCLEAN=true` for its `m` invocation, so a
product or variant change does not discard the existing installed outputs before
the dependency graph runs. Changed inputs still rebuild, and AOSP clean-spec
steps still apply. The wrapper does not invoke `m clean`, `m clobber` or
`m installclean`; use a fresh workspace or an explicit AOSP clean target when a
deliberate clean build is required. Because skipping automatic installclean can
leave stale staged files when configurations are mixed, keep repeated builds on
the same product/variant and use a fresh workspace for final validation after a
configuration change.

RiffBoot USB, SD and diagnostics now use the device codename `riffboot_rpi5` to
select the [composed board](design-docs/0003-pi5-cma.md). Their workspace output
directory is `out/target/product/riffboot_rpi5/`; untouched compatibility remains
`out/target/product/rpi5/`. Artifact prefixes and product names are unchanged.
The hardware selector remains `androidboot.hardware=rpi5`. The source command
line appends exactly the CMA argument tested on the user's SD, without an
upstream patch. Product/board evaluation, the full USB build and an isolated
execution of the real upstream boot-image recipe validate the integration. The
packaged development artifact still requires hardware acceptance.

| Command | Option | Behavior |
| --- | --- | --- |
| bootstrap | `--no-sync` | Initialize pinned manifests without downloading AOSP projects |
| bootstrap/build | `--dry-run` | Print selected commands without workspace mutations |
| bootstrap/build | `--check` | Report readiness; build also verifies synced inputs |
| bootstrap/build | `--jobs N` | Set sync/build parallelism |
| bootstrap/build | `--allow-low-memory` | Permit below-32-GiB RAM+swap development override |
| build | `--no-image` | Compile partitions without privileged image assembly |
| build | `--repack-boot RAMDISK --ramdisk-sha256 HASH --boot-output-dir DIR` | Run only the upstream FAT boot recipe with a verified existing ramdisk, in fresh staging; DIR must be new |
| build | `--variant userdebug` | Explicit development variant |
| build/release | `--allow-dirty` | Record dirty development inputs; do not publish as a reproducible release |

`--skip-image` is an alias for `--no-image`. Clean release inputs are the default;
commit reviewed source changes before a reproducible build. Never place a Clone
Hero APK or songs in product inputs or the Android source workspace.

### USB audio comparison rebuild, 2026-10-24

The user requested a separately named USB `userdebug` build to investigate the
audio regression described in [COMPATIBILITY.md](COMPATIBILITY.md#audio-initialization-failure-2026-10-24).
This uses the ordinary appliance product, not the SD-only `--diagnostics`
product; it does not add that product's offline collector or change the default
release variant. Pinned sources, app inputs, HDMI0 default, USB layout, CMA
workaround and disabled network ADB remain unchanged.

Reuse the existing `.work/aosp/out` compiled cache for this variant-only
comparison. Before switching variants, preserve and verify any raw/partition
images under the product output directory, then run AOSP's explicit
`m installclean` for `riffboot_rpi5-cp2a-userdebug`. It removes generated staging
and images but retains compiled intermediates and host tools. This explicit
step is necessary because `scripts/build.sh` disables automatic installclean.
Do not run a full clean or discard the compiled cache.

After the staging-only cleanup:

```sh
OUT_DIR=out \
  taskset -c 0,2,4,6 ./scripts/build.sh --boot-media usb --variant userdebug \
  --jobs 4 --allow-dirty --no-image
```

This CPU mask and the two temporary 8 GiB swap files are the measured workaround
for this builder, not Pi tuning or universal host settings. Compilation may use
the previously measured eight-physical-core mask after analysis releases RAM;
keep four jobs. The output directory is relative to `.work/aosp`, not to the
repository root. The `--allow-dirty`
override records the existing documentation changes; the image input digest
still matches the prior appliance. The old raw image and partition images have
verified copies in `.work/audio-userdebug-incremental-20261024/baseline-images/`;
the compressed artifact and sidecars remain untouched in `out/`.
After partition compilation, use the pinned upstream assembler
with this output directory, then `scripts/release.sh --artifact-name
riffboot-audio-check-rpi5 --product riffboot_rpi5 --variant userdebug --boot-media
usb` and the new raw image path. Do not use `--force`.

The initial empty-output attempt unnecessarily forced a from-scratch compile.
It was stopped on the user's objection after approximately 51 minutes, at about
8% of compilation, and replaced with the incremental retry. Its partial outputs
and logs are retained; they are not a completed image. An earlier absolute-output
attempt had failed during Soong/Siso bootstrap (`@config//main.star`). Neither
failure requires a change to the product inputs.

The incremental rebuild and host verification are in progress, not a confirmed audio fix.
Exact session paths, commands and remaining checks are recorded in the
[active plan](exec-plans/active/0001-first-appliance.md#usb-audio-comparison-rebuild-2026-10-24).
Test on spare media: flashing a full image erases its target. The earlier SD is
no longer available, and its successful gameplay report remains the historical
baseline without asking the user to recreate it.

## CMA diagnostic experiment

The [returned kernel/FDT evidence](diagnostics/2026-09-06-firmware-clocks.md)
justified the single-argument experiment that then
[booted successfully](diagnostics/2026-09-06-cma-boot-success.md). This section
preserves that exact historical recipe. Normal future RiffBoot/diagnostic source
builds include the workaround through the board layer. The helper accepts only
the exact pristine diagnostic raw image recorded
above and its original build-info/source-manifest sidecars in `out/`:

```sh
./scripts/make-cma-diagnostic.py \
  --baseline .work/boot-investigation-20260906/original-diagnostic.img \
  --output-dir out --jobs 4
```

It creates `out/riffboot-diagnostics-cma320-rpi5-0.1.0-dev.img` and `.img.xz`,
an `.img.xz.sha256`, and an `.experiment.json`. The only boot payload change is
appending `cma=320M@0-1G` to `cmdline.txt`. EEPROM and upstream pins are unchanged.
This is an SD-only development experiment with the same fresh userdata and
collector as its parent. It is not the USB appliance.

The helper needs Python 3.10+, GNU coreutils, mtools and xz; allow 32 GB free in
the output filesystem for a conservative copy/compression budget. Four jobs controls
compression only; no Soong, root, loop devices or mounts are used. It copies the
upstream-assembled raw image into private staging, refuses existing output names
and rejects nonregular or symlink inputs. It verifies the fixed parent hash and
provenance, unchanged partition geometry, all 386 boot payload names, the other
385 boot payload hashes, and every byte outside boot partition 1 before packaging.
The experiment record identifies the exact parent, script, command-line delta
and resulting hashes. Use a separate output directory to reproduce it; FAT
timestamps can change the resulting image checksum. Preserve the original
sidecars in `out/` because their fixed hashes bind this one experiment's parent.
An interruption can leave an incomplete set of final files. Require all four
outputs and verify the checksum before flashing; use a new output directory
for a retry instead of overwriting partial evidence.

Do not route this historical derivative through `release.sh`: its intentionally changed
boot partition must differ from the parent's `boot.img`. This helper is a fixed,
reviewable diagnostic recipe, not a new partition builder. Future source builds
package through normal `release.sh` because their `boot.img` already contains
the board override. The [spare-SD procedure](diagnostics/NON-UART.md#current-test-cma-override)
records the completed comparison. Use the working card for the next game test.

## Artifacts and provenance

The wrapper runs upstream's `bootimage systemimage vendorimage` targets and
`rpi5-mkimg.sh` with Bash error propagation enabled, so partition/write/format
failures stop the build. Default version `0.1.0-dev` produces:

```text
out/riffboot-rpi5-0.1.0-dev.img.xz
out/riffboot-rpi5-0.1.0-dev.img.xz.sha256
out/riffboot-rpi5-0.1.0-dev.build-info.txt
out/riffboot-rpi5-0.1.0-dev.source-manifest.xml
```

The first packaged USB appliance artifact was produced on 2026-09-08. Its
compressed SHA-256 is
`e130b739aeecace19cae7c85e6c0048065473b48f86b7ec12bcc39e10f105541`; the
15,360,000,000-byte raw image SHA-256 is
`73117bab12be50ffb2097a680fbff830c343bace5b19fc6be06959a42c0402cc`.
Read-only filesystem, partition-content, kernel/input/CMA, app
signature/permission, image-derived VINTF, XZ and full decompression checks
passed. The adjacent `.host-verification.txt` records the host-only evidence;
it does not claim Pi hardware validation.

SD, compatibility and diagnostic prefixes are `riffboot-rpi5-sd`,
`riffboot-compatibility-rpi5` and `riffboot-diagnostics-rpi5`.
The raw image remains in AOSP's product output.
The incremental wrapper preserves generated raw images in that directory until
the upstream image recipe creates a new one. Keep investigation baselines outside
the AOSP output tree; a verified `.img.xz` can reproduce its exact raw bytes.
The `out/` compressed artifacts and provenance are outside Android's cleanup
scope.
The wrapper refuses existing artifacts unless explicitly replaced. Run
`sha256sum -c FILE.sha256` from the artifact directory to verify a checksum.

`release.sh` packages locally; it does not sign OS releases or publish them.
Build calls it automatically. To package an existing upstream raw image:

```sh
./scripts/release.sh --workspace /path/to/aosp \
  --image /path/to/aosp/out/target/product/riffboot_rpi5/RaspberryVanillaAOSP17-YYYYMMDD-riffboot_rpi5.img \
  --product riffboot_rpi5 --variant user --boot-media usb
```

Packaging validates disk geometry, byte-for-byte agreement with the adjacent
`boot.img`, `system.img` and `vendor.img`, and a fully resolved source manifest
before compression. Keep these partition inputs beside the upstream raw image
when packaging it. Their offsets, sizes and SHA-256 hashes are recorded as build
evidence. To repeat just this read-only content check:

```sh
./scripts/verify-image-content.py /path/to/raw.img --product-out /path/to/product/output
```

Packaging records AOSP/Raspberry Vanilla/RiffBoot revisions, project
commits, source digest, dirtiness, target/medium, host and image checksums. Missing
or mismatched provenance fails. Source revisions are pinned; byte-identical raw
images are not promised because upstream assembly generates filesystem IDs and
timestamps. Standard AOSP development signing keys are not production keys.

## USB, storage and OS updates

The upstream image is 15,360,000,000 bytes with MBR partitions: boot p1, extended
p2, userdata p3, system p5, vendor p6 and metadata p7. Flash with Raspberry Pi
Imager's custom-image option or a raw writer. A whole-disk reflash erases data.
Normal flashing never rewrites the Pi EEPROM.

The USB product composes the [upstream fstab change](https://github.com/raspberry-vanilla/android_local_manifest/wiki/USB-boot)
from `mmcblk0p*` to `sda*`. The boot disk must enumerate first; insert other USB
storage after boot until enumeration is verified on hardware. This is a known
MVP limitation. The SD image retains `mmcblk0p*` and is labeled separately.

No automatic userdata expansion is implemented. The MBR arrangement puts
userdata after the extended OS partitions, but resizing user media without
recovery/hardware tests would risk songs. Larger drives initially retain unused
space beyond the image layout.

Upstream `rpi5-wrimg.sh` replaces boot/system/vendor without writing userdata or
metadata. It is a **developer-only, offline update mechanism**, requiring careful
target identification and backup. Inspect the pinned script before invoking it
from the AOSP workspace with the correct product environment. Never use an
unverified device path. Persistence through this operation remains a Pi test;
a normal-user OS updater and rollback/recovery workflow are open work. A full
image reflash is never a data-preserving update.

## Local application builds and CI

No AOSP checkout or system-wide SDK installation is needed:

```sh
python3 scripts/fetch-app-toolchain.py
./scripts/test.sh
./scripts/build-apps.sh
```

The toolchain script downloads verified Linux x86_64 artifacts into `.tools/`
using [app-toolchain.json](../scripts/app-toolchain.json): Temurin JDK 17,
build-tools 37.0.0, public stubs from AOSP `android-17.0.0_r1`, and ShellCheck
0.11.0. Checksums and provenance are pinned. No game APK is downloaded.

`test.sh` runs Python workflow/APK/layout tests, pin validation, shell syntax and
ShellCheck, and Java launch/provider/download/storage/HTTP tests. Some sandboxes
prohibit listening sockets: the suite explicitly reports skipped HTTP mutation
tests there. Run in a normal environment to exercise real loopback transfers.
Hosted CI installs mtools to exercise the small diagnostic FAT mutation fixture
and runs these local checks and app builds, not a full Android image build.

`build-apps.sh` compiles resources with `aapt2`, compiles all app Java against
Android 17, generates DEX, aligns/signs development APKs and verifies signatures.
Outputs are `out/apps/RiffBootLauncher-dev.apk` and
`out/apps/RiffBootSongManager-dev.apk`, with checksums. These are project-owned
test apps, not OS images or game binaries. The local key stays ignored in
`.tools/` and grants no platform privilege on another image. Release apps use
Soong and the platform's signing configuration.

The local app build also produces
`out/apps/RiffBootControllerCheck-dev.apk` and its checksum. This optional
foreground diagnostic app installs through Files/Package Installer from USB on
the existing working image. It has no HOME role or special permissions and is
not packaged in normal appliance products. See the
[controller check procedure](diagnostics/2026-09-07-crkd-input.md#physical-check).

Use `JAVA_HOME`, `ANDROID_JAR` and `ANDROID_BUILD_TOOLS` for an existing compatible
toolchain, or `build-apps.sh --unsigned` for compile/package checks only. API
compilation does not verify Soong product composition, system privileges,
Android lifecycle behavior or Pi drivers.

After a complete compatibility build, the pinned AOSP workspace also supports
host checks for the VINTF declarations, kernel configuration and extracted APEX
fragments. Run this separately from any other active Soong invocation:

```sh
cd .work/aosp
source build/envsetup.sh
lunch aosp_rpi5-cp2a-userdebug
taskset -c 0-3 build/soong/soong_ui.bash --make-mode -j4 check-vintf-all
```

The target builds its host tools and additional dependencies, so the first run
can take substantial time. Its logs and kernel inputs are under
`out/target/product/rpi5/obj/PACKAGING/check_vintf_all_intermediates/`.
Passing this target checks declarations and configuration; it does not exercise
running HALs, GPU/audio drivers or a Raspberry Pi.

To compile/sign/lint the project apps with Soong while keeping them out of the
stock compatibility product, use these intermediate-only targets after the
same lunch selection:

```sh
taskset -c 0-3 build/soong/soong_ui.bash --make-mode -j4 \
  RiffBootLauncher-checkbuild-soong RiffBootSongManager-checkbuild-soong \
  RiffBootLauncher-lint RiffBootSongManager-lint
```

These targets consume the managed `vendor/riffboot` snapshot staged by
`build.sh`. Ordinary module/install targets would copy apps into product staging. Keep source
inputs unchanged until image packaging has captured their digest. This session's
Soong APKs and signature/alignment/lint evidence are copied to `out/apps-soong/`.
They use AOSP's platform test certificate and default linked version code/name
37/17, while standalone development APKs use a separate test key and version
1/0.1.0-dev. Independent app releases will need explicit app version sequencing.

## Deliberate upstream updates

`manifest/pins.json` records the AOSP tag/manifest commit, repo version/hash,
Raspberry Vanilla source-manifest commit and every replacement project commit.
`raspberry-vanilla.xml` is Pi 5-only; `remove-projects.xml` applies upstream's
optional download pruning.

```sh
python3 scripts/update-upstream.py
python3 scripts/update-upstream.py --check-remote
# After reviewing upstream changes:
python3 scripts/update-upstream.py --refresh
./scripts/test.sh
```

Remote checks do not modify pins; exit 2 reports available updates. Refresh is
deliberate and refuses an unreviewed project-set change. Also review upstream
linkfiles, removals, fstab, image geometry and the documented AOSP tag. Upstream
updates must also recheck `vendor/brcm/rpi5/Android.mk`: its currently empty
`TARGET_DEVICE == rpi5` guard must not acquire rules needed by the composed
device. Check default CMA behavior before removing the explicit override. AOSP
updates are intentionally manual: verify the matching manifest commit, update
both fields, update the SDK lock when needed, reinitialize/sync and repeat the
gate. Never resolve branch heads at build time. Any future patch must appear in
`patches/series`; application failure is fatal and already-applied patches are
detected.

## Kernel and controller verification

Android does **not** compile the Pi kernel in this workflow. It copies the
`device/brcm/rpi5-kernel` prebuilt selected in `manifest/pins.json`. The current
prebuilt commit is `b4e473382893b179d5477f5d3eac22dc5c8470a1`, containing Linux
`6.18.26-gd03813ae6d7f-v8`. `manifest/kernel.json` records the matching full source
commit `d03813ae6d7f783c72dc0edb248a51abaefc7c77`, Image hash and source-file
hashes. Its embedded configuration exactly matches
`arch/arm64/configs/android_rpi5_defconfig` at that commit.

Raspberry Vanilla builds that source separately using Kleaf target
`//common:rpi5` (`tools/bazel build --config=fast --config=stamp //common:rpi5`),
whose `BUILD.bazel` selects that defconfig and builds Image, modules and DTBs.
The kernel workspace is distinct from AOSP. See the
[upstream workflow](https://github.com/raspberry-vanilla/android_kernel_manifest/tree/android-17.0).
No kernel toolchain/source sync or Linux compilation was needed for the CRKD
audit: xpad and the requested upstream change are already built into the image.

`build.sh` checks the pinned Image/configuration/compiled USB matches and Pi
keylayout before building, then extracts `Image` from the produced FAT boot
partition and checks it again. `release.sh` repeats this check before packaging.
After the returned PC / mode 8 report, these checks also cover the observed
`1430:4748` X-plorer identity and its standard AOSP keylayout, in addition to
the newer CRKD IDs and Generic.kl.
RiffBoot products additionally require the tested CMA command line. These checks
run offline and fail if controller support or the reviewed prebuilt changes.
During a deliberate prebuilt update, review the corresponding source, refresh
`manifest/kernel.json` and rerun the physical controller gate.

```sh
./scripts/check-controller-support.py --workspace .work/aosp
./scripts/check-controller-support.py --workspace .work/aosp \
  --boot-image /path/to/boot.img --require-cma --json
# Optional: additionally verify the matching kernel source/config/build files.
./scripts/check-controller-support.py --workspace .work/aosp \
  --source-dir /path/to/matching/kernel/source --json
```

The last command accepts a full kernel checkout or an evidence directory with
the three exact file paths listed in `manifest/kernel.json`; it verifies their
hashes and the CRKD entries. It does not fetch network data. The audit's checked
copies are in ignored `.work/kernel-source-evidence/`.

For an incremental boot artifact, explicitly reuse a ramdisk built for the
existing installation and media. This only reruns the pinned upstream FAT recipe
with current kernel/DTB/overlay inputs and the selected board command line:

```sh
./scripts/build.sh --diagnostics --allow-dirty \
  --repack-boot .work/aosp/out/target/product/rpi5/ramdisk.img \
  --ramdisk-sha256 5455fac44d51d0fb1dea031ca57f43a6d65c679e71122ef4007df2997bc3414d \
  --boot-output-dir out/crkd-boot-20260907
```

This example deliberately reuses the existing SD diagnostic ramdisk; its required
hash was independently matched to `ramdisk.img` extracted from the tested CMA disk
image. For another installation, verify its ramdisk before supplying its hash.
This mode needs only the workspace/Git tools, make, rsync and FAT tools; full
AOSP build memory/disk capacity checks do not apply. It does
not rebuild Android, change its product properties, or create a full disk image.
The new directory contains `boot.img` (a 128 MiB FAT partition), the copied
`Image`, resolved source manifest, `boot-info.json` and `SHA256SUMS`. Fresh staging
avoids the upstream directory target retaining an old Image during a repack;
all FAT payloads are compared to the inputs. No root, loop device or mount is
needed. Verify with `cd out/crkd-boot-20260907 && sha256sum -c SHA256SUMS`.

**This boot partition is not a whole-disk image for Pi Imager.** It is a build
and verification artifact; its kernel already matches the working installation,
so reflashing it will not supply a missing CRKD patch. The
[closed investigation](exec-plans/completed/0002-crkd-controller.md) established
working native inputs and a Clone Hero Android preset mismatch. Manual game
mapping is accepted for the current milestone; automatic mapping is deferred and
requires no further kernel/image build or diagnostic run. A fresh full appliance
build still uses the ordinary `build.sh` workflow above.

## Execution evidence, 2026-09-05–06

Host: Ubuntu 22.04.5 / WSL2, x86_64 Ryzen 7 9800X3D, 16 logical CPUs, 30 GiB RAM
plus 8 GiB swap, initially 954 GiB free disk. No Pi is attached.

* Pinned host tool downloads/checksums, installation and repeated setup passed.
* Full pinned source sync completed: all 1,071 projects passed revision and
  strict cleanliness checks. Initial HTTP 429 errors were resolved with bounded
  retries/four sync workers and repair of interrupted generated checkouts.
* All documented host prerequisites are installed; compatibility build preflight
  passes. Loop devices exist on the real host. `sudo -n true` requires a password;
  WSL's standard root execution is available for authorized host operations.
* The requested four-job build reached Soong dependency analysis, then was
  OOM-killed. A four-CPU-affinity retry also exhausted the host's original 8 GiB
  swap. A third attempt completed the partition build with four jobs and two
  temporary 8 GiB swap files (24 GiB total swap). Analysis used four-CPU affinity;
  the compiler scheduler later used eight CPUs while retaining four jobs.
  Both temporary files were disabled/removed after the final app build; the
  original 8 GiB swap and unrelated Docker loop mapping remain intact. Exact logs
  are in the active plan. No upstream source or Pi performance setting changed.
* Upstream raw-image assembly passed through WSL's standard root execution path.
  All 386 boot payload files match their inputs, including the pinned ARM64
  kernel. System/vendor properties identify Android 17/API 37 and userdebug;
  ramdisk and vendor fstab copies match the upstream SD configuration.
* Final local tests and APK evidence are in the
  [active execution plan](exec-plans/active/0001-first-appliance.md).
* The compressed SD compatibility artifact is 606,271,060 bytes. FAT/ext4 checks,
  exact boot/system/vendor byte comparison, compressed checksum, complete XZ
  decompression and raw hash comparison all pass. See
  [the artifact record](COMPATIBILITY.md#built-compatibility-artifact-2026-09-06)
  for its path and SHA-256.
* VINTF system/vendor checks and the full kernel-aware comparison passed on
  checksummed inputs extracted from the actual image, including 64 APEX files.
  After its tools were available, the aggregate `check-vintf-all` dependency
  build was intentionally interrupted; its remaining staging dependencies were
  unnecessary for these direct image checks.
* Both Soong app builds, platform signatures, alignment and min/target SDK
  28/37 checks passed. Lint reports zero errors and 61/27 warnings; the
  compatibility-related flag/version warnings were checked against the pinned
  configuration and final APKs. The full repository suite passed 31 Python tests,
  launcher policy checks, all 59 song assertions with real loopback, manifest
  validation and shell checks. Documentation links/whitespace checks passed.
* The image's additional `.host-verification.txt` sidecar records the actual host
  checks and their limits at packaging time. No Pi test was performed during
  that builder session. The subsequent user-reported no-HDMI failure and
  read-only card inspection are recorded in the
  [boot investigation](diagnostics/2026-09-06-sd-boot-display.md).
