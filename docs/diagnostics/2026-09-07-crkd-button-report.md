# CRKD PC / mode 8: returned Android button evidence

Status: **investigation closed; automatic mapping deferred and non-blocking for
the current appliance milestone**. All five fret pairs reach Android. The user
confirms that Clone Hero maps Green to L2 with the X-plorer selected; the physical
Green fret produces BUTTON_A. The user then replaced the Green binding with that
physical fret; the game changed the label from `L2` to `Button 1`, and Green
selected Guest. Manual game mapping is the accepted workaround. The kernel/xpad
and Android keylayout paths function correctly; Clone Hero's Android build falls
back to generic gamepad fret mappings. No current kernel, Android input, event,
APK or image change is called for. Other controls, persistence and complete
gameplay remain unverified, without keeping this investigation active. See the
[closed plan](../exec-plans/completed/0002-crkd-controller.md) and
[future compatibility-mode backlog](../BACKLOG.md#clone-hero-guitar-compatibility-mode).
This report was captured by the user on the Pi; the build agent inspected the
returned file and recorded the subsequent game-menu observations.

## Evidence

Input: `out/riffboot-controller-report.txt`, created by Controller Check at
`2026-09-07T22:31:28+0000`. SHA-256:
`83d20c590923e9fc5bd4ed8b993344e6ace0b827a26474c55b93efddbb068e01`.
The original is preserved without modification; the parsed summary is
`out/riffboot-controller-analysis.json`.

The reported OS is Android 17/API 37, diagnostic product `rpi5`, kernel
`6.18.26-gd03813ae6d7f-v8`. The guitar is Android input device 6, reporting
**`1430:4748`, RedOctane Guitar Hero X-plorer**, with keyboard/gamepad/joystick
sources. This is the compatibility identity observed with the user's CRKD
Les Paul set to **PC / mode 8**. Do not infer that the connected hardware is an
original RedOctane guitar or change the platform/dial setting.

The first five physical presses, using the requested Green/Red/Yellow/Blue/Orange
order, produced these clean pairs. Color attribution uses that requested order;
the app itself records codes, not physical button labels.

| Fret | Android key | Linux scan code | Down → Up (ms after test start) |
| --- | --- | --- | --- |
| Green | `KEYCODE_BUTTON_A` (96) | 304 | 8184 → 8304 |
| Red | `KEYCODE_BUTTON_B` (97) | 305 | 10620 → 10722 |
| Yellow | `KEYCODE_BUTTON_Y` (100) | 308 | 12240 → 12372 |
| Blue | `KEYCODE_BUTTON_X` (99) | 307 | 14526 → 14676 |
| Orange | `KEYCODE_BUTTON_L1` (102) | 310 | 16110 → 16260 |

There are 18 retained key events, below the 160-event cap, including all five
fret pairs. At 24912 and 27744 ms, Start and right-stick-click are both pressed
at the same timestamp and later released together. No Select/Back key event is
present. The user was unsure which controls were Back/D-pad and reported possible
accidental joystick movement. Do not attribute the simultaneous keys to a
particular physical action or diagnose a firmware fault from this alone.

The motion ring is full at 80 events, with its earliest retained sample at
43939 ms. It shows X/Y motion, repeated Z sweeps from approximately -1 to +1,
and RZ changes between approximately 0 and -1. The history cannot prove the
earlier strum or D-pad actions; their hat capabilities are advertised, but no
hat transition remains in this report. Physical whammy/tilt assignment is not
labelled by the app. Axis activity did not overwrite the separate fret log.

## What this establishes

The observed Green event travels through Linux input and Android's mapping into
an ordinary foreground application. All five frets have the conventional
XInput guitar assignments. The proposed missing-CRKD-kernel-patch explanation
does not fit this test: the guitar is using xpad's existing X-plorer entry,
independent of the newer `0351`/`3651` additions.

Unlike the hypothetical CRKD VID/PIDs in the initial audit, `1430:4748` selects
AOSP's existing `Vendor_1430_Product_4748.kl`. The file is packaged by
`frameworks/base/data/keyboards/Android.bp`'s `keylayout_data` module. Read-only
extraction from the built system image at
`/system/usr/keylayout/Vendor_1430_Product_4748.kl` matches the source byte for
byte (SHA-256
`a282bdd73cb02e651540b12f853ab7e3e9924f1d7112c40f24c5eeb00ce08f0a`). The report's
trigger/right-stick axis names and 0.125 deadzones are consistent with that
layout. No custom keylayout or Linux remap is indicated.

At the time of the report, the user confirms no manual binding had been attempted
and expects PC / mode 8 to work automatically. The Android report by itself does
not inspect Clone Hero's assigned controller, bindings or input plugin. The
subsequent game-menu observations below establish a specific binding mismatch and
its manual correction. One successful fret sequence does not prove absence of
intermittent dropouts or full gameplay.

The user subsequently reports that Start and strum work in Clone Hero, Orange
acts as Back, and Green still does nothing. This is a game-menu observation,
separate from the captured Android events: Orange produced `BUTTON_L1`, not
Android `KEYCODE_BACK` or `BUTTON_SELECT`. The official
[gamepad mapping table](https://wiki.clonehero.net/books/clone-hero-manual/page/controls)
recommends LT for Green and LB for Red. A gamepad binding is therefore a specific
candidate explanation for these symptoms. That table is a recommendation, not
evidence of the installed game's actual bindings; inspect those before claiming
the guitar was automatically assigned a gamepad profile.

The next user observation is that the controller mapper displays **Logitech
Wireless Mouse**, while no Guest profile has been selected. The captured mouse
(`046d:4091`, sources `0x01002313`) and keyboard (`046d:4023`, sources
`0x01000311`) both advertise Android's `SOURCE_JOYSTICK` bit and a single generic
axis. This explains their eligibility for a joystick list; it does not establish
how Clone Hero chose the displayed mouse or which player currently owns the
guitar. Inspecting the mouse's bindings would not establish the guitar's mapping.
The user then followed the assignment check and confirmed the displayed name
**RedOctane Guitar Hero X-plorer**. No input device has been disabled or
reclassified based on the initial mouse observation.

With the X-plorer selected, the user reports that Green still cannot select Guest
and that its binding is **L2**. The previously captured physical Green sends
`BUTTON_A`, not L2. This confirms an incorrect game binding for Green and explains
why assigning the guitar alone did not solve Guest selection. It is consistent
with the documented gamepad layout above; the other in-game fret assignments
and the mechanism that selected that layout have not been inspected. In
particular, Red=L1 remains an inference from Orange acting as Back.

The user clarifies that the Green row contains **Keyboard=A** and
**Controller=L2**. Those are independent bindings. The keyboard entry means the
letter A (`KEYCODE_A`); the captured guitar event is controller A
(`KEYCODE_BUTTON_A`). Matching the letter in the keyboard column therefore does
not make that column a binding for the physical guitar. A game binding test must
use the Controller column and the physical fret rather than assume a particular
game-specific label for Android's button code.

The user then selected Green's Controller binding, chose Replace and pressed the
physical Green fret. The displayed controller label changed from **L2** to
**Button 1**, and Green successfully selected Guest. This user-performed physical
test confirms that the game accepts the Android-delivered Green button when it is
bound explicitly. It does not establish why the initial default was L2, whether
other controls have correct bindings, whether the change persists, or whether a
fresh installation maps the guitar automatically.

PC / mode 8 is successfully producing the observed X-plorer identity and standard
fret events. Choosing a protocol on the guitar and selecting a matching preset
inside the game are separate operations. Windows XInput exposes a controller
[subtype](https://learn.microsoft.com/en-us/windows/win32/api/xinput/ns-xinput-xinput_capabilities)
that applications can use for specialized handling; that Windows API is not the
Android input path tested here. The exact automatic-detection logic in the
installed Android APK has not been inspected. CRKD's current
[multi-platform compatibility chart](https://crkd.gg/pages/multi-platform-guitar-controller-compatibility)
lists Clone Hero under PC and Fortnite Festival under Android. This is not proof
that Android Clone Hero cannot work, nor a reason to change the user's mode; it
does not establish a guarantee of the same automatic guitar preset on Android.
The later [published Android preset audit](2026-09-07-android-guitar-defaults.md)
found the specific fallback configuration that accounts for these symptoms in
official v1.1.0.6142-final: an empty Android XInput guitar definition, enabled
unknown-gamepad support, and generic Green=L2/Red=L1 defaults. The Pi's exact
installed version and active Rewired map GUID were not captured, so that static
audit and the user-performed observations remain distinct evidence.

## Accepted workaround and hardware limits

Keep the working SD and PC / mode 8. Manual mapping inside Clone Hero is accepted
for the current milestone. No reflash or repeated diagnostic run is required.

For an incorrect fret binding, use the game's Controller/Gamepad column and bind
the corresponding physical fret, as verified for Green. Remaining fret bindings,
combinations, Back/D-pad, complete gameplay, reconnect and persistence were not
fully tested. Whammy and tilt require separate physical verification. These are
recorded hardware limits for ordinary appliance validation or future settings
work, not additional tasks to keep this automatic-mapping investigation open.

This is the game's supported control-mapping workflow, not a controller-mode
change or a proposed OS remapping. See the official
[keyboard/control mapper instructions](https://wiki.clonehero.net/books/guitars-drums-controllers/page/keyboard-and-gamepads)
and [control replacement instructions](https://wiki.clonehero.net/books/clone-hero-manual/page/controls).
The successful Green rebinding and Guest selection validate that one game-setting
correction. Manual rebinding does not establish automatic guitar mapping on a
fresh install. No game binary was modified for this physical test.

## Maintained verification

The build verifier now also checks xpad's X-plorer name, `0x1430` USB interface
matches, its `1430:4748` source entry, and AOSP's existing X-plorer keylayout.
Failure tests cover removal of that identity/USB match/layout and changes to
Green or axis mappings. This extends regression coverage to the mode actually
observed. It changes no kernel, Android input mapping or appliance behavior,
so no replacement image/APK is needed for this step.

The real source/kernel/boot checks pass. The full `scripts/test.sh` run passes
89 Python tests (including 17 controller tests), manifest/shell checks, launcher
checks and 59 real-loopback song assertions. The log is
`.work/logs/crkd-xplorer-tests-20260907.log`. Physical Clone Hero validation is
partially complete; full controls, gameplay and persistence are recorded as
unverified. Automatic setup is deferred to the settings backlog and
does not block the current milestone.
