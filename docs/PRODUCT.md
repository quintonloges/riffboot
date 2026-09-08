# RiffBoot product

RiffBoot is an independent, experimental Raspberry Pi 5 rhythm-game appliance.
Its target experience is flash, boot, connect a controller, install Clone Hero
from the official source after accepting its EULA, add personal songs, and play.
Android is the implementation, not a prerequisite for using the product.

## Initial scope

Only Raspberry Pi 5 arm64 is supported as a development target. HDMI video/audio,
stock clocks, generic upstream USB HID and Bluetooth support are retained. USB
mass-storage boot is first-class when the user's existing EEPROM boot order
allows it. The image never changes EEPROM configuration.

RiffBoot remains HOME and a recovery surface. A configured boot may launch Clone
Hero once; missing packages, failed starts, exits and crashes return to HOME.
Automatic launch requires a previously successful play session acknowledged by
the user. Settings, networking and recovery remain accessible without ADB.

The initial shell offers Play, Install/update, Songs, Controllers, Network,
Display/audio, Advanced Settings and power actions. Existing system settings
handle networking and hardware configuration. No Google account, GApps,
analytics, advertising, network ADB or project telemetry is part of the product.

## Distribution and data

No Clone Hero APK or songs are shipped. The isolated provider obtains third-party
software only from its official source after affirmative EULA acceptance.
Release metadata records source and integrity provenance; missing official
checksums must never be represented as verified publisher checksums.

Songs belong to persistent userdata, with a discoverable shared directory,
USB import and an explicitly enabled LAN upload session. The LAN service is
off by default. It must not bind to an arbitrary public interface or configure
router forwarding. OS update procedures must preserve userdata; flashing a
complete disk image is a fresh installation and is not a data-preserving update.

## Acceptance gates

The basic native Android game-viability gate passed by user report on 2026-09-07:
the game plays through cleanly on Pi 5. Full appliance acceptance and measured
performance remain open; see [the gameplay record](diagnostics/2026-09-07-gameplay-success.md).

1. A pinned upstream image boots on Pi 5 and the current official Android game
   installs and launches. Until observed, all appliance builds are experimental.
2. The shell installs the game without shell access and safely recovers from exit,
   crash, failed install and removal. Reboot returns to the game after setup.
3. A CRKD guitar in supported PC/USB receiver mode and generic USB controllers
   work. Manual controller mapping inside Clone Hero is accepted for the current
   milestone; automatic five-fret preset selection is deferred and does not block
   it. This is a test example, not a controller-specific architecture. Optional
   future compatibility settings are recorded in the
   [backlog](BACKLOG.md#clone-hero-guitar-compatibility-mode).
4. Personal songs imported from USB and LAN scan and play; userdata survives an
   OS update. Recovery and Settings work with a keyboard/controller.
5. A sustained representative song plays at 1080p/60 with HDMI audio at stock
   settings. No tuning is justified without recorded before/after measurements.

See [compatibility](COMPATIBILITY.md), [build instructions](BUILD.md) and the
[active execution plan](exec-plans/active/0001-first-appliance.md) for evidence
and remaining work. A release cannot be described as flash-and-play until these
gates have been observed on hardware.
