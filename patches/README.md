# Upstream patches

RiffBoot currently applies no source patches. Product inheritance, a product
fstab override, apps and overlays are sufficient for the initial composition.

If a patch becomes unavoidable, add it below `patches/`, add a line to `series`
in the form `project/path relative-patch-file`, and document the upstream issue,
reason and removal condition. Bootstrap applies the series with `git apply` and
fails if a patch cannot be applied cleanly.

The CRKD xpad change `806ec7b797adc1cc9b11535307638a55ddfb873c` is already present
in the source of the pinned Pi 5 prebuilt kernel; do not add a duplicate patch.
`manifest/kernel.json` records the matching kernel source revision and checked
source/image hashes. See [the controller investigation](../docs/diagnostics/2026-09-07-crkd-input.md).
The AOSP checkout contains the prebuilt Image, not a build of `xpad.c`; a future
kernel patch must target a separately pinned kernel source checkout and rebuild
the prebuilt inputs, rather than patching an unused driver or editing a binary.
