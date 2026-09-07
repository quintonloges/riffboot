# Preserve the compatibility workaround documented in docs/design-docs/0003-pi5-cma.md.
include device/brcm/rpi5/BoardConfig.mk

BOARD_KERNEL_CMDLINE += cma=320M@0-1G
