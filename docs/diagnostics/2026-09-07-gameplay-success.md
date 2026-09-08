# Pi 5 native Android gameplay confirmation

Date: 2026-09-07. Status: **basic game-viability gate passed, user reported**.

The user confirms that the native Android Clone Hero APK on the Pi 5 is a viable
target and that the game plays through cleanly, following the completed
[controller investigation](../exec-plans/completed/0002-crkd-controller.md).
This advances the evidence from installation, menu access and Green rebinding
to a completed playthrough. No repeat installation or controller diagnostic is
needed to proceed with the first full appliance image.

The preceding hardware record identifies a Pi 5 16 GB running the working
[CMA diagnostic SD](2026-09-06-cma-boot-success.md), with a CRKD Les Paul in
PC / dial 8 and manual game mapping. Preserve that working setup. This new
confirmation supplies no fresh image hash, installed APK version/hash, controller
firmware, song duration, display mode or instrumented performance capture. The
host-inspected official APK remains a separate piece of evidence; do not assign
its version or digest to the Pi installation without checking.

The report establishes practical native Android gameplay on the tested Pi. It
does not establish measured 1080p/60 frame pacing, HDMI audio quality/latency,
individual whammy/tilt behavior, reconnect or reboot persistence, generic
controller coverage, or the RiffBoot appliance's first-run and recovery flows.
Automatic guitar mapping stays deferred; these limits do not reopen that work.

The next milestone is a source-built appliance with RiffBoot HOME, consented
official installation, USB/LAN song import and safe game exit/startup behavior.
Its hardware acceptance must use separate boot media and preserve this working
SD. See [the active plan](../exec-plans/active/0001-first-appliance.md) and
[appliance acceptance](../COMPATIBILITY.md#appliance-acceptance-after-the-gate).
