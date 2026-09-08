# RiffBoot backlog

## Clone Hero Guitar Compatibility Mode

Status: **deferred; not a blocker for the current appliance milestone**.
Revisit when RiffBoot-specific settings/configuration infrastructure is designed.
No compatibility mode is implemented or enabled in the current image.

- [ ] Design an optional Clone Hero Guitar Compatibility Mode in RiffBoot settings.

Preserve native input behavior by default. Compatibility fixes should be optional,
narrowly scoped, reversible, and applied only when the normal path does not work.

The current workaround is manual controller mapping inside Clone Hero. The CRKD
Les Paul in **PC / dial 8** delivers expected X-plorer-compatible inputs through
Linux and Android. Clone Hero's Android build falls back to generic gamepad fret
mappings; manually binding the physical Green fret records `Button 1` and permits
Guest selection. The kernel/xpad path and Android keylayout function correctly.
This is not a current kernel, Android input or flashing defect.

Future feature requirements:

* Default **OFF**, with explicit enablement only for a controller detected by
  Android/Clone Hero whose normal fret mapping is incorrect.
* Preserve controllers that already work. Prefer controller-specific behavior
  using verified VID/PID and device identity; avoid a global remapping rule.
  The observed CRKD identity is `1430:4748`, `RedOctane Guitar Hero X-plorer`;
  do not assume all CRKD modes or devices use that identity or event layout.
* Provide a clear, reversible way to restore native/default behavior.
* Consider a controller test/calibration UI before applying or saving settings.
  Tilt and whammy require separate hardware verification; fret success does not
  establish either axis's correctness.
* Provisioning known-good Clone Hero mappings or another narrowly scoped
  compatibility mechanism may be considered. The implementation mechanism is
  intentionally undecided until the settings/configuration work begins.

No additional preference reverse engineering, PlayerPrefs/Rewired injection,
APK patching, OS remapping or image changes are part of the closed investigation.
Retain the evidence without treating unverified axes or automatic mapping as a
reason to resume this task during the current milestone.

Evidence: [closed investigation](exec-plans/completed/0002-crkd-controller.md),
[kernel audit](diagnostics/2026-09-07-crkd-input.md),
[physical input report](diagnostics/2026-09-07-crkd-button-report.md), and
[Android preset audit](diagnostics/2026-09-07-android-guitar-defaults.md).

Any eventual implementation must demonstrate its explicit OFF/default behavior,
working controller-specific mappings when enabled, restoration of native/default
behavior, and preservation of working keyboards/gamepads. Hardware validation of
frets, navigation, reconnect/persistence, whammy and tilt belongs to that feature's
acceptance work; none is claimed by this backlog entry.
