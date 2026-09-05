# AGENTS.md

## Mission

This repository builds a flash-and-play Raspberry Pi 5 rhythm-game appliance.

The user experience should resemble LibreELEC: flash an image, boot the device, perform minimal setup, and enter the primary application without needing to understand Android or AOSP.

Android is an implementation detail.

## Read first

Before substantial work, read the relevant sources of truth:

* `docs/PRODUCT.md` — product goals, scope, and user experience
* `docs/ARCHITECTURE.md` — system design and component boundaries
* `docs/BUILD.md` — supported build/bootstrap workflow
* `docs/COMPATIBILITY.md` — hardware, Android, and Clone Hero compatibility
* `docs/design-docs/` — accepted design decisions
* `docs/exec-plans/active/` — active multi-session implementation plans

Do not turn this file into an encyclopedia. Put durable detail in `docs/`.

## Core constraints

* Primary hardware target is Raspberry Pi 5 arm64.
* Base the OS on AOSP plus Raspberry Vanilla.
* Prefer a custom product layer, overlays, packaged apps, configuration, and composition over upstream forks.
* Keep upstream revisions pinned and reproducible.
* Do not vendor the complete AOSP source tree into this repository.
* Keep upstream modifications narrowly scoped and explicit under `patches/`.
* Preserve generic Android USB HID/game-controller support.
* Do not require Google Play Services, GApps, or a Google account.
* Do not add project telemetry or analytics.
* Do not expose ADB over the network in release defaults.
* Do not overclock or force performance tuning without measured evidence.

## Clone Hero boundary

Clone Hero is third-party proprietary software.

Never:

* commit or redistribute a Clone Hero APK
* embed the APK in a release image
* mirror Clone Hero binaries
* distribute copyrighted song packs
* imply official affiliation with Clone Hero

RiffBoot may help a user obtain Clone Hero directly from its official source after affirmative EULA acceptance.

Keep third-party download/update logic isolated behind a provider boundary.

## User experience invariants

Normal configured boot should end in Clone Hero.

If Clone Hero is missing, exits, or fails, the system must fall back safely to the appliance launcher.

Do not create boot loops.

Keep an advanced path to ordinary Android Settings.

Normal users must not require ADB, shell access, package management, or knowledge of Android filesystem internals.

Song storage is persistent user data and must survive ordinary OS updates.

## Repository boundaries

Expected project-owned areas:

* `manifest/`
* `product/`
* `apps/`
* `overlays/`
* `scripts/`
* `patches/`
* `docs/`

Do not commit generated AOSP trees, `out/` build products, downloaded third-party APKs, credentials, signing secrets, or local machine configuration.

## Working style

Inspect before editing.

Use existing upstream mechanisms before inventing replacements.

Prefer the smallest change that establishes the required behavior.

Do not perform broad cleanup or unrelated refactors while solving a targeted problem.

If architecture or behavior changes, update the corresponding source-of-truth document in the same change.

For substantial multi-session work, create or update an execution plan under `docs/exec-plans/active/`. Move completed plans to `docs/exec-plans/completed/`.

When hardware is unavailable, distinguish automated verification from hardware verification. Never report an unperformed Raspberry Pi test as passing.

## Standard entry points

Prefer repository scripts over undocumented manual command sequences:

* `./scripts/bootstrap.sh` — initialize/sync the supported AOSP workspace
* `./scripts/build.sh` — build the supported RiffBoot image
* `./scripts/test.sh` — run repository-local validation
* `./scripts/release.sh` — produce release artifacts when implemented

If these scripts change, keep `docs/BUILD.md` synchronized.

## Definition of done

A change is not complete merely because code was written.

Run the strongest relevant tests/builds available.

Report what was actually verified.

For image-affecting work, identify any remaining Pi 5 hardware checks explicitly.

Preserve the core product test:

A normal user should be able to flash the image, boot a Pi 5, install Clone Hero through the appliance flow, connect a supported controller, add their own songs, and play without needing to know Android is underneath.
