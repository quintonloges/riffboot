# 0001: Compose a Pi 5 appliance on maintained upstream

Date: 2026-09-05. Status: accepted architecture; image and hardware gates open.

## Decision

Use Raspberry Vanilla `android-17.0` with its documented AOSP
`android-17.0.0_r1` release. Pin the AOSP manifest commit, Raspberry Vanilla
manifest provenance, every replacement project and repo tool. Keep the upstream
Pi 5 kernel, firmware, HALs, generic controller support and stock tuning.
RiffBoot is a product layer with framework-Java apps, explicit overlays and
narrow patches only when composition cannot establish the required behavior.

The USB product substitutes the same fstab paths described by the upstream USB
guide. A separately named SD product retains the upstream SD paths. This makes
the supported medium explicit in the build and image name; it does not attempt
unverified partition-discovery or modify EEPROM state.

HOME remains the recovery surface. Launch attempts are consumed synchronously
before dispatch and limited to one per boot. A human confirms a successful test
play before enabling automatic startup. PackageInstaller retains user consent,
signature and downgrade enforcement. Third-party release metadata and network
acquisition live behind a provider; no game binary is an image input.

## Consequences

Hardware compatibility can be tested first with the untouched upstream SD
product. The USB appliance then needs its own boot, installation, game, recovery
and import acceptance run. An Android version downgrade needs observed evidence.

There is no custom Wi-Fi stack, controller driver, overclock, governor setting,
song catalog, automatic OS updater or permanent remote service in this slice.
The small UI delegates configuration to retained system Settings and uses
userdata for persistent songs. LAN upload is a short foreground session; its
[threat model](0002-song-transfer.md) is documented separately.

Reproducibility means recorded and recreatable source inputs and tooling. It
does not yet mean byte-identical raw disk images: upstream generates timestamps,
partition identifiers and filesystem metadata at assembly time. Public releases
also require controlled signing, applicable upstream license/source compliance,
and an observed Pi 5 acceptance record. The current build is experimental.

## Evidence

* [Raspberry Vanilla build instructions](https://github.com/raspberry-vanilla/android_local_manifest/tree/android-17.0)
* [Pi 5 image builder](https://github.com/raspberry-vanilla/android_device_brcm_rpi5/blob/android-17.0/mkimg.sh)
* [Upstream USB boot configuration](https://github.com/raspberry-vanilla/android_local_manifest/wiki/USB-boot)
* [AOSP host requirements](https://source.android.com/docs/setup/start/requirements)
* [Current official game release](https://clonehero.net/releases/v1.1.0.6142/)

Concrete source pins are in `manifest/pins.json`; test evidence and remaining
gates are in [COMPATIBILITY.md](../COMPATIBILITY.md).
