# Architecture

## Source and image composition

AOSP and Raspberry Vanilla form the OS. Immutable inputs live under `manifest/`.
`scripts/bootstrap.sh` uses Android's repo workflow in an external/generated
workspace and snapshots owned build inputs at `vendor/riffboot`; it does not
vendor Android sources or link the workspace recursively into itself.
`product/` defines `riffboot_rpi5`, inheriting the Pi 5 tablet product.
Its `product/riffboot_rpi5/BoardConfig.mk` includes the upstream board and adds
the tested `cma=320M@0-1G` boot workaround. SD, USB and diagnostic products select
this board through device codename `riffboot_rpi5`; the hardware selector remains
`rpi5`. The pure compatibility product keeps the original upstream board.
Upstream image-generation machinery creates the raw image.
RiffBoot adds only its product configuration, apps and documented overlays or
explicit patches. The default appliance variant is `user` with network ADB off.
Release signing, verified boot and SELinux behavior remain hardware/release gates.

The pinned `device/brcm/rpi5-kernel` project supplies a prebuilt ARM64 Image,
DTBs, overlays and modules. The Android build copies these; it does not compile
Linux. `manifest/kernel.json` records the corresponding Raspberry Vanilla Linux
source revision, defconfig and checked hashes. xpad, USB HID and evdev are already
built in, including upstream CRKD LP/SG support. Build and packaging validate the
prebuilt and the Image extracted from the FAT boot partition, retaining generic
Android input mappings. See [the source/input audit](diagnostics/2026-09-07-crkd-input.md).

The SD-only `riffboot_rpi5_diagnostics` userdebug product inherits the upstream
compatibility product directly, without the appliance layer. It adds a bounded
init-started collector under `product/diagnostics/`, with userdata storage and a
new FAT evidence directory for offline retrieval. It adds no remote service.
Future source builds include the same CMA board workaround as the appliance.
The earlier collector-only diagnostic image remains a preserved reference.
The fixed-parent `scripts/make-cma-diagnostic.py` recipe created the image that
then booted successfully on the user's Pi 5 16 GB. Its evidence justified the
normal board composition; future builds do not need post-build editing.
See the [accepted decision](design-docs/0003-pi5-cma.md) and
[successful hardware test](diagnostics/2026-09-06-cma-boot-success.md).

## Components

* `apps/launcher/`: `RiffBootLauncher` / `org.riffboot.launcher`, HOME and first
  run UI, official game provider, download verification and PackageInstaller.
  Android's installer owns package signature enforcement and consent.
* `apps/song-manager/`: `RiffBootSongManager` / `org.riffboot.songs`, a separate
  user-facing storage/import app. Shared files live under
  `/storage/emulated/0/RiffBoot/Songs`, backed by userdata, not a system image or
  an app-private directory removed on uninstall. Actual game path selection and
  rescan behavior are compatibility gates.
* Existing AOSP Settings: network, Bluetooth/controllers, sound/display, advanced
  configuration and emergency recovery. Generic controller drivers are preserved.
* `apps/controller-check/`: optional, independently installable foreground input
  observer for unresolved controller faults. It records Android device identities,
  key scan codes and axes during an explicit test and exports through the document
  picker. It has no HOME role, permissions, remapping or background capture, and
  is not included in normal appliance products.

Applications use framework Java APIs and Soong; no third-party runtime library
or Google services are needed. The apps are platform-signed system apps. The
launcher requests SHUTDOWN for the system power confirmation and
REQUEST_INSTALL_PACKAGES for consented installs, never silent INSTALL_PACKAGES.
The launcher's Soong module installs its one-permission allowlist in the system
partition's permissions configuration. Songs checks shared-storage special
access and requests local-network permission when needed. No shared system UID
is used. Local Java tests exercise policy and untrusted data handling; host
resource compilation and API compilation complement the full AOSP build.

## Controller compatibility boundary

Preserve native input behavior by default. Compatibility fixes should be optional,
narrowly scoped, reversible, and applied only when the normal path does not work.
Manual controller mapping inside Clone Hero is accepted for the current appliance
milestone. The CRKD PC / dial 8 investigation established working xpad and Android
keylayout delivery; automatic game preset selection is deferred and does not block
the milestone. No controller event semantics or image behavior changes follow.

A future **Clone Hero Guitar Compatibility Mode** belongs in RiffBoot-specific
settings/configuration, defaults OFF, and must preserve controllers that already
work. Its implementation mechanism is intentionally undecided. Controller identity,
reversibility and hardware calibration requirements are recorded in the
[backlog](BACKLOG.md#clone-hero-guitar-compatibility-mode).

## Launch and acquisition boundary

HOME may make one automatic game-launch attempt per boot. The attempt is
persisted before dispatch; returning to HOME never triggers a loop. First-run
manual play does not itself prove the game works: the user confirms a successful
session before automatic launching is enabled. That acknowledgment consumes the
current boot in the same durable update, so the first automatic attempt can only
occur after a later boot. A missing or unlaunchable package leaves the shell
available. No component reboots to recover the game.

Only the provider knows official acquisition URLs. It supplies version, official
source, EULA, checksum status and provenance from the packaged
`clonehero-release.properties` asset. The current publisher checksum is SHA-1,
not a fabricated SHA-256. Downloads
are untrusted, bounded and restricted to reviewed HTTPS origins; redirects must
meet the same rules. The archive identity is checked before Android's installer
handles the user's confirmation and update-signature checks. RiffBoot does not
embed or mirror the APK and does not silently accept third-party terms.
An in-app WebView reads only official HTTPS terms without JavaScript, cookies,
analytics or a dependency on an installed browser. Installer I/O runs off the UI
thread; persisted session state and explicit retry handle interrupted installs.

## Song transfer boundary

USB import uses Android's document picker and a user-selected source tree. File
names and recursive imports are bounded, existing songs are preserved on error,
and partial imports are kept out of the playable directory. LAN upload is an
explicit foreground session, disabled by default, bound to a private local IPv4
address, with a random session token and no routing configuration. It advertises
an HTTP service through mDNS where available and always shows a usable address.
The browser transfers personal song folders, without providing a song catalog.
NSD advertises an HTTP service; it does not promise the hostname `riffboot.local`.
Complete batches move atomically into a newly reserved import wrapper. See the
[transfer decision and threat model](design-docs/0002-song-transfer.md).

## Updates and evidence

Userdata p3 is separate from replaceable boot p1/system p5/vendor p6; metadata is
p7 inside the MBR extended partition. Upstream's offline partition writer leaves
userdata/metadata intact. No automatic OS updater, recovery partition or
userdata expansion is implemented. Fresh flashing erases data. Builds
record the source manifest, project revision, host and artifact checksum.
Hardware-dependent claims are recorded only after a real Pi test. See
[compatibility](COMPATIBILITY.md) and [build](BUILD.md).
