# Android guitar default-selection boundary

Status: **investigation closed; automatic mapping deferred and non-blocking for
the current appliance milestone**. The CRKD Les Paul in **PC / mode dial 8**
delivers the standard X-plorer identity and fret events through Linux and Android.
The user physically confirmed
that replacing Clone Hero's Green `L2` binding with the Green fret records
`Button 1` and allows Green to select Guest. This confirms a usable game-side
binding; it does not establish automatic mapping on a fresh install, complete
gameplay or binding persistence. Manual Clone Hero mapping is the accepted
workaround. The accepted conclusion is working kernel/xpad and Android keylayout
delivery, with Clone Hero's Android build falling back to generic gamepad fret
mappings. This is not a current RiffBoot kernel, Android input or flashing defect.
The [closed plan](../exec-plans/completed/0002-crkd-controller.md) records the
disposition; [Clone Hero Guitar Compatibility Mode](../BACKLOG.md#clone-hero-guitar-compatibility-mode)
is future settings work, default OFF, optional, narrowly scoped and reversible.
Its implementation is intentionally undecided. No further preference analysis,
PlayerPrefs/Rewired injection, APK patching, OS remapping or image changes are
part of this task. Preserve the evidence below without reopening the investigation.

Static inspection of the official Android **v1.1.0.6142-final** package found a
specific preset gap: its XInput guitar definition has no Android mapping, while
fallback gamepad support is enabled and the generic gameplay map assigns Green
to the left trigger. That configuration is consistent with the observed Green=L2
and Orange-as-Back symptoms. The exact version installed on the Pi and its runtime
Rewired hardware GUID have not been captured; the inspected official package is
a candidate, not an extraction from the Pi. These evidence limits are preserved;
they are not outstanding diagnostic requests for the current milestone.

## Published APK evidence

The unmodified APK was obtained directly from the
[publisher's release](https://github.com/clonehero-game/releases/releases/tag/v1.1.0.6142-final)
for local static inspection after the physical Green test. It is retained only
under ignored `.work/controller-input-analysis/`; it is not included in a
RiffBoot image or release. The inspected file is 972,263,641 bytes:

* SHA-1 `9123ee69435df799220380e273edbd998a58db4e`, matching the
  [official release page](https://clonehero.net/releases/v1.1.0.6142/).
* SHA-256 `76973cb440e00c48fb120e73709313af40af4072a1a14363d20c00227ba75678`,
  matching the Android asset's `digest` in the
  [publisher's GitHub release metadata](https://api.github.com/repos/clonehero-game/releases/releases/tags/v1.1.0.6142-final).
* `scripts/check-apk.py` passes: package `com.srylain.CloneHero`, version code 1,
  version name `v1.1.0.6142-final`, minimum SDK 25, target SDK 36, and native
  `arm64-v8a`, `armeabi-v7a`, `x86_64` libraries. This is package inspection, not a
  host installation or hardware gameplay test.

Unity version is `2022.3.62f3`. UnityPy 1.25.3 and TypeTreeGeneratorAPI 0.0.10
were installed in an isolated, ignored virtual environment. The latter reads
IL2CPP metadata and the native library as data to reconstruct missing serialized
schemas; no game code was run. The local audit normalizes IL2CPP assembly names
without `.dll` and uses UnityPy's versioned native MonoBehaviour header to
preserve its alignment. It checks complete object consumption and header/script
references. Tool installation reports with dependency hashes, the audit script
and extracted working data remain under `.work/controller-input-analysis/`.

The resulting small, derived report is
`out/riffboot-controller-defaults-report.json`. The historical reproduction recipe
is retained below; no rerun or further reverse engineering is requested now:

```sh
.work/controller-input-analysis/venv/bin/python \
  .work/controller-input-analysis/inspect-presets.py
```

This is an investigation recipe for this exact, checksum-checked APK, not a
general asset parser or a product build dependency. Complete extracted game
assets are not committed. The report records hashes and asset/path IDs so these
findings can be checked against the same official package.

### The two preset paths

Inside `assets/bin/Data/data.unity3d`:

| Asset and path ID | Finding |
| --- | --- |
| `sharedassets0.assets`, 265 | ControllerDataFiles registers the guitar definition and gamepad template below. |
| `sharedassets0.assets`, 433 | `XInputGuitar`, GUID `217c5027-dbf3-4bac-9818-08c9f75467ef`; Windows `xInput` matches guitar subtypes 6, 11 and 7 and maps the fret buttons. `fallback_Android` has no product-name match, no axes, no buttons and no variants. |
| `sharedassets0.assets`, 403 | Gamepad template, GUID `83b427e4-086f-47f3-bb06-be266abd1ca5`; defines left/right shoulders and triggers, face buttons, Start/Back and D-pad. |
| `sharedassets0.assets`, 452 and `level1`, 9186 | Rewired InputManager prefab and scene instance both enable `android_supportUnknownGamepads`. Both contain the same relevant guitar and gamepad action maps. |
| `sharedassets0.assets`, 453 and `level1`, 10279 | Enabled `UserDataStore_PlayerPrefs`, `loadDataOnStart=1`, prefix `RewiredSaveData`. |

The relevant gameplay maps are category 1, layout 3. The layout's name is
`Guitar` in both cases; that label alone does not mean a guitar hardware
definition was selected. Map 5 targets the XInput guitar GUID. Map 3 targets
the generic gamepad template GUID:

| Game action | XInput guitar map 5 | Generic gamepad map 3 |
| --- | --- | --- |
| Green | Green/A | Left Shoulder 2 (LT/L2) |
| Red | Red/B | Left Shoulder 1 (LB/L1) |
| Yellow | Yellow/Y | Right Shoulder 1 (RB/R1) |
| Blue | Blue/X | Right Shoulder 2 (RT/R2) |
| Orange | LB | Bottom face button/A |
| Start | Start | Center 2/Start |
| Strum up/down | Strum bar up/down | D-pad up/down |

Rewired documents that its Android unknown-gamepad option treats an unrecognized
controller as a standard Android gamepad. Its supported-controller table lists
XInput guitar recognition on Windows, with no Android extended definition.
These are consistent with the inspected package. They do not mean raw guitar
buttons cannot be used on Android. See
[Rewired's Android configuration](https://guavaman.com/projects/rewired/docs/RewiredEditor.html)
and [controller support table](https://guavaman.com/projects/rewired/docs/SupportedControllers.html).

The gamepad path provides a specific explanation consistent with the observations:
physical Green sends A,
whereas Green's default expects L2; physical Orange sends L1, which this map
assigns to Red, consistent with the reported menu Back action. Start and strum retain usable
assignments. Rebinding Green to the received `Button 1` explicitly corrects that
one action. This is a supported inference from the packaged defaults plus the
physical observations, not a capture of the installed game's runtime map GUID.

PC / mode 8 selects the intended guitar protocol. Windows can use the guitar's
XInput subtype to choose map 5. Android exposes the working buttons and device
identity through a different API; the application's Android definition must
recognize them. The dial setting cannot supply that missing application preset.

## Verified input path

The captured report identifies the controller as `1430:4748`,
`RedOctane Guitar Hero X-plorer`, with Android keyboard, gamepad and joystick
sources. The requested Green/Red/Yellow/Blue/Orange sequence produced
`BUTTON_A`, `BUTTON_B`, `BUTTON_Y`, `BUTTON_X` and `BUTTON_L1`; Green was Linux
scan code 304. See [the returned button report](2026-09-07-crkd-button-report.md)
and its preserved input, `out/riffboot-controller-report.txt`.

The pinned kernel source contains the X-plorer entry with `mapping=0` and
`XTYPE_XBOX360` at
`.work/kernel-source-evidence/d03813ae6d7f783c72dc0edb248a51abaefc7c77/drivers/input/joystick/xpad.c:308`.
The same driver registers the table name and USB input ID at lines 1958-1975.
Its ordinary Xbox 360 packet path reports `BTN_A`, `BTN_B`, `BTN_X`, `BTN_Y`,
shoulders, Start/Select, hat and axes at lines 896-966. It has no guitar-specific
packet parser or exported instrument subtype.

AOSP's existing
`.work/aosp/frameworks/base/data/keyboards/Vendor_1430_Product_4748.kl:16-58`
is explicitly named for the X-plorer. It maps scan code 304 to `BUTTON_A` and
the remaining buttons and axes to standard Android game-controller events. The
copy extracted from the built system image was verified byte-identical to this
source. The captured Green event therefore matches both kernel and Android layouts; no
missing driver event or keylayout mapping explains the game's former `L2`
default.

## Metadata Android gives an application

Linux `xpad` gives evdev the device name, USB input ID and generic button/axis
capabilities. Android's native `InputDeviceIdentifier` contains name, location,
unique ID, bus, vendor, product, version and a generated descriptor:
`.work/aosp/frameworks/native/include/input/InputDevice.h:35-63`.

The Java `InputDevice` object receives the controller number, name, vendor and
product IDs, bus, descriptor, source bitfield, keyboard data and device
capabilities at
`.work/aosp/frameworks/base/core/java/android/view/InputDevice.java:526-544`.
Its public identity and source getters are at lines 937-994 and 1051-1076.
Native input classes include generic `GAMEPAD` and `JOYSTICK`, with no guitar or
instrument class, at
`.work/aosp/frameworks/native/services/inputflinger/reader/include/EventHub.h:73-103`.

Consequently, an Android game can identify this controller by the X-plorer name,
`1430:4748`, descriptor and standard capabilities, but Android does not deliver
the Windows XInput guitar subtype. Adding Linux support for another USB ID does
not add such metadata to Android.

## Configuration limits

Keylayout files translate Linux keys and axes to Android events. They do not
select an application's controller preset, and this device's existing mapping
already preserves the standard xpad events.

Input device configuration files are selected by vendor/product/version and then
canonical name in
`.work/aosp/frameworks/native/libs/input/InputDevice.cpp:63-96`. Their documented
`device.type` values are only `rotaryEncoder` and `externalStylus`; there is no
guitar type or application-profile property. See
`.work/aosp/frameworks/native/services/inputflinger/docs/device_configuration.md:1-19`.

Android 17 also contains a signature-protected controller remapping facility,
but it changes the events delivered to every application for that device and
does not declare an instrument type or choose a game preset. It is outside this
task's requirement to preserve standard xpad behavior.

RiffBoot's `CloneHeroProvider` supplies reviewed release and acquisition metadata
to the launcher. It does not control Clone Hero settings. See
`apps/launcher/src/org/riffboot/launcher/provider/CloneHeroProvider.java` and the
provider boundary in [ARCHITECTURE.md](../ARCHITECTURE.md#launch-and-acquisition-boundary).
The inspected APK's manifest exposes the Unity launcher activity with MAIN,
LAUNCHER and LEANBACK_LAUNCHER. It declares no controller-profile import intent,
receiver, service or content provider. Its enabled Rewired datastore uses
PlayerPrefs; Unity documents Android PlayerPrefs as application SharedPreferences
([Unity reference](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/PlayerPrefs.html)).
These are evidence for an application-owned configuration path, not a supported
RiffBoot import API. No documented external controller-preset hook was found in
the inspected manifest, datastore configuration or official control workflow.
This inspection does not prove the absence of every possible internal code path.

Writing private game preferences at boot would be version-dependent game
configuration injection. Relabeling physical Green as an Android trigger would
change normal input semantics without adding guitar recognition. Neither is a
maintainable implementation of the requested upstream xpad behavior, and neither
was added. No OS input or launcher runtime change follows from this audit.

## Retained upstream bug draft (deferred)

Historical draft only; nothing has been submitted to Clone Hero, Rewired or CRKD.
It records a possible upstream correction, not a task to pursue now or a decision
about how the future optional RiffBoot compatibility mode will be implemented.

**Android X-plorer-compatible guitar gets gamepad fret defaults: Green=L2,
Orange acts as Back.** With a CRKD Les Paul in PC / mode 8, Android reports
`1430:4748`, `RedOctane Guitar Hero X-plorer`. All five frets produce conventional
Android A/B/Y/X/L1 events. The game shows Green=L2 with that controller selected;
replacing Green with the physical fret yields `Button 1` and allows Guest
selection. Start and strum already work. No manual bindings existed before this
test. The Pi's installed game version remains to be recorded; the static preset
gap above was independently found in the official v1.1.0.6142-final Android APK.

The upstream correction described by this draft is an Android hardware
definition/default map for this X-plorer identity, selecting five-fret actions from the
standard Android events instead of the generic gamepad action defaults. Match
the instrument specifically, preserving ordinary Xbox/gamepad defaults and
existing user bindings. Android whammy/tilt axes need their own verified mapping;
do not copy Windows axis indices blindly. New CRKD VID/PIDs can be covered when
their actual Android event layouts are verified.

Acceptance for such a future automatic fix would require Guest selection with
physical Green before manual binding, correct five-fret play and navigation,
verified axes, reconnect
and relaunch persistence, plus unchanged ordinary gamepad/keyboard operation.
An updated official APK or a documented external profile API would give RiffBoot
a maintainable integration path. The user-performed manual correction is useful
evidence and is accepted for the current milestone. Automatic setup is deferred
and is not a current milestone gate. Rebuilding or reflashing the already-correct
kernel cannot add this application preset. Optional RiffBoot compatibility work
will choose its mechanism later under the backlog's native-by-default principle.

## Logitech classification is separate

The same hardware report shows the Logitech keyboard (`046d:4023`) and mouse
(`046d:4091`) advertising `SOURCE_JOYSTICK` and one generic axis. EventHub derives
joystick classification from evdev key and absolute-axis capability bitmasks
before loading a keylayout:
`.work/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp:2573-2645`.
Unmapped joystick axes receive generic Android axis numbers in
`.work/aosp/frameworks/native/services/inputflinger/reader/mapper/JoystickInputMapper.cpp:173-230`.
The Android report does not expose the exact raw capability codes responsible.

An `.idc` file has no property that removes the joystick class, and a `.kl` file
loads after classification. Android's excluded-input-device list removes an
entire named node rather than only its joystick source. Disabling either
Logitech device would therefore risk losing working keyboard or mouse input and
is not justified by the current evidence.

The Logitech entries can make generic joystick lists noisy, but they do not
explain the Green binding mismatch: the game still showed Green as `L2` after
the user selected the X-plorer. Treat any future Logitech capability correction
as a separate issue and require raw evdev capability evidence first.
