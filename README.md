# RiffBoot

An independent, open-source Raspberry Pi 5 appliance project for Clone Hero.
The intended experience is flash, boot, install the game from its official
source, add your own songs and play. Android stays underneath a small appliance
shell. RiffBoot is not affiliated with or endorsed by Clone Hero.

**Development status:** experimental; no published appliance image yet. A local
USB appliance artifact is now packaged at
`out/riffboot-rpi5-0.1.0-dev.img.xz` and passes host-side image, filesystem,
composition, provenance and VINTF checks. The next step is the first full Pi 5
USB acceptance run: boot, install Clone Hero, import songs and exercise recovery.
The working CMA diagnostic SD remains the fallback. Controllers, HDMI audio and
sustained 1080p/60 on the appliance remain unverified.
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
