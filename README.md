# RiffBoot

An independent, open-source Raspberry Pi 5 appliance project for Clone Hero.
The intended experience is flash, boot, install the game from its official
source, add your own songs and play. Android stays underneath a small appliance
shell. RiffBoot is not affiliated with or endorsed by Clone Hero.

**Development status:** experimental; no published appliance image yet. The user
has booted the local CMA diagnostic SD into Android on a Pi 5 16 GB. Its logs
confirm firmware/graphics recovery with the existing EEPROM; see the
[successful boot investigation](docs/diagnostics/2026-09-06-cma-boot-success.md).
The workaround is now composed into future RiffBoot builds. The next step is
the [official Clone Hero install/play gate](docs/COMPATIBILITY.md#minimal-pi-side-gate)
on that working SD. Game compatibility, controllers, audio, USB boot and sustained
1080p/60 remain unverified.
See [compatibility and acceptance gates](docs/COMPATIBILITY.md).

* [User guide](docs/USER-GUIDE.md): flash, setup, controllers, songs and recovery.
* [Build and test](docs/BUILD.md): pinned AOSP/Raspberry Vanilla build workflow.
* [Product](docs/PRODUCT.md) and [architecture](docs/ARCHITECTURE.md).
* [Implementation status](docs/exec-plans/active/0001-first-appliance.md).

```sh
./scripts/test.sh
./scripts/bootstrap.sh --check
./scripts/bootstrap.sh
./scripts/build.sh
```

The full OS build needs a capable Linux builder; ordinary CI runs local checks.
No Clone Hero APK, copyrighted song pack, Google services, telemetry or network
ADB service is included. The game is acquired directly from its official source
after the user accepts its EULA. Songs are persistent user data; fresh flashing
erases them and is not a data-preserving OS update.

Project-owned code is licensed under [Apache-2.0](LICENSE). Upstream components
and third-party software retain their own licenses; see [NOTICE](NOTICE).
