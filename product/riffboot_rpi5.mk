# Raspberry Vanilla uses fixed block paths. Its documented USB-boot procedure is
# therefore represented as a product override rather than an upstream patch.
# Product copy resolution keeps the first mapping for a destination, so these
# entries must precede the inherited Raspberry Vanilla mappings.
PRODUCT_COPY_FILES += \
    vendor/riffboot/product/ramdisk/fstab.rpi5.usb:$(TARGET_COPY_OUT_RAMDISK)/fstab.rpi5 \
    vendor/riffboot/product/ramdisk/fstab.rpi5.usb:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.rpi5

# Keep the Raspberry Vanilla board, HALs, generic HID mappings and Settings.
$(call inherit-product, device/brcm/rpi5/aosp_rpi5.mk)
$(call inherit-product, vendor/riffboot/product/riffboot_common.mk)

PRODUCT_DEVICE := riffboot_rpi5
PRODUCT_NAME := riffboot_rpi5
PRODUCT_BRAND := RiffBoot
PRODUCT_MANUFACTURER := RiffBoot
PRODUCT_MODEL := RiffBoot for Raspberry Pi 5
