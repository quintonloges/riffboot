# CRKD Les Paul input investigation and regression protection

Started and closed: 2026-09-07. Status: **investigation closed; automatic mapping
deferred and non-blocking for the current appliance milestone**, by user decision.
All five frets reach Android. Rebinding physical Green from L2 to Button 1 in
Clone Hero allows Guest selection. Manual game controller mapping is the accepted
workaround; closing this investigation does not claim automatic mapping or full
gameplay validation.

Subsequent evidence: the user has now confirmed a clean Android playthrough on
Pi 5. See [the gameplay record](../../diagnostics/2026-09-07-gameplay-success.md).
This advances the appliance plan; automatic mapping remains deferred and this
investigation stays closed. Unverified gameplay statements below describe the
evidence available at investigation closeout.

## Closeout decision

The accepted conclusion is that the CRKD Les Paul in PC / dial 8 delivers the
expected X-plorer-compatible inputs through working kernel/xpad and Android
keylayout paths. Clone Hero's Android build falls back to generic gamepad fret
mappings instead of choosing the appropriate five-fret preset. Manual rebinding
works. This is not a current RiffBoot kernel, Android input or flashing defect.

Preserve the current image, native events and evidence. No further kernel or
keylayout changes, preference reverse engineering, PlayerPrefs/Rewired injection,
APK patching, or OS remapping are part of this task. Future optional settings
work is recorded as [Clone Hero Guitar Compatibility Mode](../../BACKLOG.md#clone-hero-guitar-compatibility-mode),
default OFF, controller-specific and reversible, with its mechanism undecided.
Revisit that feature when RiffBoot settings/configuration infrastructure is built.

## Original objective

Make the CRKD Les Paul usable in Clone Hero on Pi 5 Android, keeping PC / mode 8,
the working CMA boot configuration, generic input, and launcher recovery intact.
Verify the kernel and Android boundary before changing either.

## Findings

The pinned `device/brcm/rpi5-kernel` commit
`b4e473382893b179d5477f5d3eac22dc5c8470a1` contains prebuilt
`6.18.26-gd03813ae6d7f-v8`. Its matching Raspberry Vanilla kernel source is
`d03813ae6d7f783c72dc0edb248a51abaefc7c77`. The embedded configuration is identical
to that source's `arch/arm64/configs/android_rpi5_defconfig` and already enables
`CONFIG_JOYSTICK_XPAD=y`, USB, evdev and generic USB HID.

All five additions from upstream `806ec7b797adc1cc9b11535307638a55ddfb873c`
are already in the matching `xpad.c`. The binary contains the three device names
and both CRKD vendor matches for wired and wireless Xbox 360 interfaces. The
existing successful CMA boot export records xpad registration. Applying the
upstream change again would not fix the reported fault.

The user now reports successful Android boot and Clone Hero installation, with
Start and strum working but Green initially absent. Earlier compatibility records
predate this observation. The subsequent returned report identifies the guitar as
`1430:4748` X-plorer and contains all five conventional fret press/release pairs,
including Green/scan 304/BUTTON_A. See the
[button evidence](../../diagnostics/2026-09-07-crkd-button-report.md).

## Work

- [x] Identify prebuilt source, full source revision, configuration and build path.
- [x] Compare the requested upstream patch against matching source and binary.
- [x] Check Android input mappings and preserve standard xpad behavior.
- [x] Add source/configuration/binary/boot-payload regression checks to builds.
- [x] Produce and verify the smallest appropriate boot artifact using the
  existing upstream recipe; retain historical artifacts and CMA.
- [x] Provide a no-ADB input observation path if source inspection cannot locate
  the runtime fault.
- [x] Run repository validation and relevant artifact checks.
- [x] Capture actual guitar identity/events and confirm all five fret pairs
  through Android from the user-performed test.
- [x] Confirm the selected X-plorer and its incorrect Green=L2 game binding.
- [x] Verify the physical Green fret records as Button 1 after manual replacement
  and selects Guest.
- [x] Inspect the official Android candidate's guitar/gamepad defaults and
  supported external configuration boundary; record the preset gap.
- [x] Accept manual game mapping and defer automatic mapping to the settings backlog.
- [x] Record remaining hardware limits without keeping this investigation active.

Other fret bindings, remaining buttons, axes, reconnect, gameplay and persistence
were not fully verified. They remain ordinary appliance or future feature
validation, not reasons to continue automatic-mapping work for this milestone.
Whammy and tilt specifically need separate hardware checks. Existing findings,
test results and artifact checksums are retained below as historical evidence.

## Completed host work

`manifest/kernel.json` locks the source/Image evidence. Offline controller checks
now guard build/preflight/release; the source option also validates the exact
xpad entries, source defconfig and Kleaf route. The installed vendor Generic.kl
matches the reviewed source. No kernel patch or custom Android mapping was
needed to establish existing support.

The optional `apps/controller-check` app is independently installable from USB;
it records all physical Android key codes/scan codes and joystick changes during
an explicit foreground test, with separate bounded logs and document-picker
export. No HOME role, permissions, injection, network service or default product
installation was added. The standalone Android 17 build/sign/alignment checks
pass for all three project apps.

`build.sh --diagnostics --allow-dirty --repack-boot
.work/aosp/out/target/product/rpi5/ramdisk.img --ramdisk-sha256
5455fac44d51d0fb1dea031ca57f43a6d65c679e71122ef4007df2997bc3414d
--boot-output-dir out/crkd-boot-20260907` passed. It reruns the upstream FAT recipe
in fresh staging without AOSP analysis or Linux compilation. The expected
ramdisk hash was matched independently to the tested CMA disk. All 386 resulting
boot payloads match that tested baseline, preserving graphics/CMA and controls.
The upstream workspace is clean; RiffBoot is a recorded dirty development build.

* FAT boot artifact: `out/crkd-boot-20260907/boot.img`, SHA-256
  `cf27fdd89c208fd900c107fbb4b1e798478a5721606749da6994534fb8537438`.
* Copied kernel Image: `out/crkd-boot-20260907/Image`, SHA-256
  `15e8ca7959467b23b02fcf7ebb36bde3f1e47882341f4c37463a2ff0bef6d73c`.
* Controller checker: `out/apps/RiffBootControllerCheck-dev.apk`, SHA-256
  `210987d2c5069b0356fb6e655be26fa38958c9c264d270adb3f01b59b4bdb0dc`.

Final `scripts/test.sh`: 86 Python tests, manifest/shell checks, launcher checks
and 59 real-loopback song assertions passed. Source/config/binary/boot checks,
FAT read-only checks, payload comparison and artifact checksums also passed.
Logs are `.work/logs/crkd-*-20260907.*`; detailed evidence and physical steps are
in [the input report](../../diagnostics/2026-09-07-crkd-input.md).

## Returned hardware evidence

The user returned `out/riffboot-controller-report.txt`, SHA-256
`83d20c590923e9fc5bd4ed8b993344e6ace0b827a26474c55b93efddbb068e01`, and confirmed no
manual game binding had been attempted before that capture. Green and all frets
reach Android correctly using xpad's X-plorer entry and AOSP's existing X-plorer
keylayout. The user was unsure about Back/D-pad and may have moved sticks
inadvertently; the 80-motion ring overwrote earlier samples, while all fret keys
survive in the separate key ring. Full axis/strum validation is not established
by that file.

The verifier now protects the observed `1430:4748` path as well as the original
CRKD IDs. Its real source/Image/boot check passes, and the built system's extracted
X-plorer keylayout matches the reviewed source. No runtime inputs changed and no
new image is needed. The parsed evidence is `out/riffboot-controller-analysis.json`;
the refreshed static evidence is `.work/logs/crkd-xplorer-verification-20260907.json`.

The refreshed `scripts/test.sh` run passes 89 Python tests, including 17 focused
controller tests, manifest/shell checks, launcher checks and 59 real-loopback
song assertions. The complete log is `.work/logs/crkd-xplorer-tests-20260907.log`.
`git diff --check` also passes. No runtime change requires another build here.

The user reports Orange acting as Back, Start/strum working and Green inactive.
The mapper initially displayed Logitech Wireless Mouse; both Logitech devices
advertise joystick sources in the capture. After the assignment check, the user
confirmed RedOctane Guitar Hero X-plorer in the mapper, with Green still failing
and **Green bound to L2**. The captured physical Green produces A. This confirms
the incorrect Green binding and shows that assignment alone was insufficient.
Other game bindings and the origin of this initial mapping remain unobserved.
The user clarified the two Green cells are Keyboard=A and Controller=L2. Record
that keyboard letter A and the captured controller BUTTON_A are distinct input
codes; the keyboard cell does not bind the guitar. PC / mode 8 remains fixed.

The user subsequently replaced Green's Controller binding with the physical Green
fret. The game changed its label from L2 to Button 1, and Green then selected
Guest. This verifies one manual binding and the immediate Guest action. Full
controls/gameplay, reconnect and persistence remain unverified; PC / mode 8 and
standard OS inputs are preserved. Manual binding is the accepted workaround.
Automatic fresh-install mapping is deferred and does not block this milestone
or closure of the investigation.

## Android preset audit after the manual Green test

Static inspection of the official Android v1.1.0.6142-final candidate found an
empty Android mapping in its XInput guitar hardware definition. Both packaged
Rewired InputManagers enable unknown-gamepad fallback. Their generic gamepad
action map assigns Green to LT/L2 and Red to LB/L1, while the separate XInput
guitar action map has the expected fret assignments. This is consistent with the
observed Green=L2 and Orange-as-Back behavior. The exact installed Pi APK version
and runtime Rewired GUID remain uncaptured; the static candidate evidence does
not claim a runtime trace of that instance.

The APK's two publisher hashes, package/ABI metadata, seven full serialized
objects and their native headers pass the focused audit. The derived report is
`out/riffboot-controller-defaults-report.json`, SHA-256
`c207211dee25df100e67120d320ebe218ac2e605ee4eba45bd08eacd5cd216d0`.
The isolated tools, exact official APK, local inspection script and validation
log remain under ignored `.work/controller-input-analysis/`. No game binary,
asset or private preference was modified or included in RiffBoot build products.

No supported external controller-preset import was found in the inspected APK's
manifest, enabled PlayerPrefs datastore or official control workflow. These are
retained findings, not a request for further reverse engineering. The
[preset audit and unsubmitted upstream bug draft](../../diagnostics/2026-09-07-android-guitar-defaults.md)
record the exact gap and required behavior. No speculative OS remap was added.
The current kernel, CMA boot fixes and launcher remain unchanged; no new boot or
disk image was produced for that analysis. This plan is archived as a closed
investigation with an accepted workaround and deferred feature work. The future
compatibility mechanism is intentionally undecided; the backlog defines its
scope without committing to an upstream change or a particular implementation.

## Documentation closeout verification

The closeout changes only Markdown documentation, moves this plan out of active
work and adds the deferred settings backlog item. `git diff --check` and all
118 local documentation link/anchor checks pass. A before/after scope check
confirms unchanged hashes for non-documentation repository files and unchanged
metadata for 21 existing image/kernel/APK artifacts. The original physical input
report and derived preset report retain their recorded SHA-256 hashes above.

No runtime, kernel, keylayout, controller event, Clone Hero APK or current image
change was made during closeout. The existing CMA boot fixes remain intact.
No build, full test-suite rerun, further APK analysis or new hardware test was
performed; the earlier verification results remain historical evidence.
