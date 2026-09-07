PRODUCT_PACKAGES += \
    RiffBootLauncher \
    RiffBootSongManager

# Release builds use the standard AOSP user variant and never request TCP ADB.
# USB debugging remains an explicit advanced-user Settings choice.
PRODUCT_SYSTEM_PROPERTIES += \
    persist.adb.tcp.port=-1 \
    service.adb.tcp.port=-1

RIFFBOOT_VERSION ?= development
PRODUCT_PRODUCT_PROPERTIES += \
    ro.riffboot.version=$(RIFFBOOT_VERSION)
