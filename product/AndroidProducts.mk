PRODUCT_MAKEFILES := \
    $(LOCAL_DIR)/riffboot_rpi5.mk \
    $(LOCAL_DIR)/riffboot_rpi5_sd.mk \
    $(LOCAL_DIR)/riffboot_rpi5_diagnostics.mk

COMMON_LUNCH_CHOICES := \
    riffboot_rpi5-cp2a-user \
    riffboot_rpi5-cp2a-userdebug \
    riffboot_rpi5_sd-cp2a-user \
    riffboot_rpi5_sd-cp2a-userdebug \
    riffboot_rpi5_diagnostics-cp2a-userdebug
