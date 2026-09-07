# Upstream patches

RiffBoot currently applies no source patches. Product inheritance, a product
fstab override, apps and overlays are sufficient for the initial composition.

If a patch becomes unavoidable, add it below `patches/`, add a line to `series`
in the form `project/path relative-patch-file`, and document the upstream issue,
reason and removal condition. Bootstrap applies the series with `git apply` and
fails if a patch cannot be applied cleanly.
