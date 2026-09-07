# Diagnostic SD image: stock Raspberry Vanilla plus a bounded local collector.
# This product intentionally does not inherit riffboot_common.mk.
$(call inherit-product, device/brcm/rpi5/aosp_rpi5.mk)

ifeq ($(TARGET_BUILD_VARIANT),userdebug)
    PRODUCT_COPY_FILES += \
        vendor/riffboot/product/diagnostics/riffboot-collect-diagnostics.sh:$(TARGET_COPY_OUT_VENDOR)/bin/riffboot-collect-diagnostics \
        vendor/riffboot/product/diagnostics/riffboot-diagnostics.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/riffboot-diagnostics.rc
endif

PRODUCT_DEVICE := riffboot_rpi5
PRODUCT_NAME := riffboot_rpi5_diagnostics
