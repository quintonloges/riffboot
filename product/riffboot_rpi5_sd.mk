# The SD variant intentionally retains Raspberry Vanilla's mmcblk0 fstab.
$(call inherit-product, device/brcm/rpi5/aosp_rpi5.mk)
$(call inherit-product, vendor/riffboot/product/riffboot_common.mk)

PRODUCT_DEVICE := riffboot_rpi5
PRODUCT_NAME := riffboot_rpi5_sd
PRODUCT_BRAND := RiffBoot
PRODUCT_MANUFACTURER := RiffBoot
PRODUCT_MODEL := RiffBoot for Raspberry Pi 5
