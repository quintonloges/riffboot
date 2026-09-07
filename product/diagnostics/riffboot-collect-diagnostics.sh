#!/system/bin/sh
# One-shot, bounded graphics boot evidence collector for the SD diagnostic image.
# Android's mksh implements local variables.
# shellcheck disable=SC3043

PATH=/system/bin:/system/xbin:/vendor/bin
export PATH
umask 077

STATE_ROOT=/data/misc/riffboot-diagnostics
CAPTURE_DIR=${STATE_ROOT}/capture-001
STATUS_FILE=${CAPTURE_DIR}/status.txt
EXPORT_STATUS=${STATE_ROOT}/export-status.txt
BOOT_DEVICE=/dev/block/mmcblk0p1
BOOT_MOUNT=${STATE_ROOT}/boot-mount
EXPORT_DIR=${BOOT_MOUNT}/riffboot-diagnostics
SELF=/vendor/bin/riffboot-collect-diagnostics

MAX_EXPORT_BYTES=8388608
MAX_LOGCAT_BYTES=1572864
MAX_DMESG_BYTES=786432
MAX_FDT_BYTES=1048576
MAX_DRM_BYTES=262144
MAX_PROPERTIES_BYTES=65536
MAX_CMDLINE_BYTES=8192
MAX_MEMINFO_BYTES=131072
MAX_DEFERRED_BYTES=131072
MAX_IOMEM_BYTES=262144
MAX_INTERRUPTS_BYTES=262144
MAX_MODULES_BYTES=131072
MAX_UNAME_BYTES=16384
MAX_TIMEOUT_BUDGET_SECONDS=227
EXPORT_MARKER_RESERVE_BYTES=1024
SAMPLE_DELAY_SECONDS=30

emit_drm_state() {
    local node attribute driver binding
    printf '%s\n' '== /dev/dri modes and labels =='
    if [ -d /dev/dri ] && [ ! -L /dev/dri ]; then
        ls -laZ /dev/dri
    else
        printf '%s\n' '/dev/dri unavailable or not a directory'
    fi

    printf '%s\n' '== DRM class devices and driver links =='
    for node in /sys/class/drm/*; do
        if [ ! -e "${node}" ] && [ ! -L "${node}" ]; then
            continue
        fi
        ls -ldZ "${node}"
        if [ -L "${node}/device/driver" ]; then
            printf 'device_driver='
            readlink "${node}/device/driver"
        fi
        for attribute in status enabled modes dpms uevent; do
            if [ -f "${node}/${attribute}" ] && [ ! -L "${node}/${attribute}" ]; then
                printf '%s:\n' "${attribute}"
                head -c 8192 "${node}/${attribute}"
                printf '\n'
            fi
        done
    done

    printf '%s\n' '== platform graphics driver bindings =='
    for driver in \
        /sys/bus/platform/drivers/v3d \
        /sys/bus/platform/drivers/vc4 \
        /sys/bus/platform/drivers/vc4-drm \
        /sys/bus/platform/drivers/vc4_hdmi; do
        if [ ! -d "${driver}" ] || [ -L "${driver}" ]; then
            continue
        fi
        ls -ldZ "${driver}"
        for binding in "${driver}"/*; do
            if [ -L "${binding}" ]; then
                printf '%s -> ' "${binding##*/}"
                readlink "${binding}"
            fi
        done
    done
}

emit_selected_properties() {
    local property
    for property in \
        ro.build.fingerprint \
        ro.build.version.incremental \
        ro.build.version.release \
        ro.build.version.sdk \
        ro.product.device \
        ro.product.name \
        ro.product.model \
        ro.boot.hardware \
        ro.boot.verifiedbootstate \
        ro.debuggable \
        ro.hardware.egl \
        ro.hardware.vulkan \
        ro.hardware.hwcomposer \
        ro.egl.apex \
        drm.gpu.vendor_name \
        ro.kernel.qemu \
        debug.renderengine.backend \
        debug.sf.renderengine.backend \
        vendor.hwc.drm.ctm \
        vendor.hwc.drm.force_mode \
        init.svc.surfaceflinger \
        init.svc.bootanim \
        sys.boot_completed; do
        printf '%s=%s\n' "${property}" "$(getprop "${property}")"
    done
}

case "${1-}" in
    --emit-drm-state)
        emit_drm_state
        exit 0
        ;;
    --emit-selected-properties)
        emit_selected_properties
        exit 0
        ;;
    --export-existing-capture)
        ;;
    '')
        ;;
    *)
        exit 64
        ;;
esac

record_status() {
    printf '%s=%s\n' "$1" "$2" >> "${STATUS_FILE}"
}

record_export_status() {
    if [ -L "${EXPORT_STATUS}" ]; then
        return 1
    fi
    printf '%s=%s\n' "$1" "$2" >> "${EXPORT_STATUS}"
}

bounded_command() {
    local output label limit duration partial exit_file sink_status bytes command_status
    output=$1
    label=$2
    limit=$3
    duration=$4
    shift 4
    partial=${output}.partial
    exit_file=${output}.exit.partial

    if [ -e "${output}" ] || [ -L "${output}" ] ||
       [ -e "${partial}" ] || [ -L "${partial}" ]; then
        record_status "${label}.status" refused_existing_output
        return 1
    fi

    (
        timeout -k 1 "${duration}" "$@"
        command_status=$?
        printf '%s\n' "${command_status}" > "${exit_file}"
    ) 2>&1 | head -c "${limit}" > "${partial}"
    sink_status=$?

    if [ "${sink_status}" -ne 0 ]; then
        rm -f "${partial}" "${exit_file}"
        record_status "${label}.status" output_sink_failed
        record_status "${label}.sink_status" "${sink_status}"
        return 1
    fi
    if ! mv "${partial}" "${output}"; then
        record_status "${label}.status" output_move_failed
        return 1
    fi
    bytes=$(stat -c %s "${output}" 2>/dev/null)
    case "${bytes}" in
        ''|*[!0-9]*)
            record_status "${label}.status" output_stat_failed
            rm -f "${exit_file}"
            return 1
            ;;
    esac
    if [ -f "${exit_file}" ] && [ ! -L "${exit_file}" ]; then
        command_status=$(head -n 1 "${exit_file}")
        rm -f "${exit_file}"
    else
        command_status=unknown
    fi
    record_status "${label}.status" captured_bounded
    record_status "${label}.bytes" "${bytes}"
    record_status "${label}.command_status" "${command_status}"
    record_status "${label}.sink_status" "${sink_status}"
    if [ "${bytes}" = "${limit}" ]; then
        record_status "${label}.possibly_truncated" true
    else
        record_status "${label}.possibly_truncated" false
    fi
}

bounded_file() {
    local source output label limit
    source=$1
    output=$2
    label=$3
    limit=$4
    if [ -f "${source}" ] && [ ! -L "${source}" ]; then
        bounded_command "${output}" "${label}" "${limit}" 3 cat "${source}"
    else
        if ! printf 'unavailable: %s\n' "${source}" > "${output}"; then
            record_status "${label}.status" output_write_failed
            return 1
        fi
        record_status "${label}.status" unavailable
        record_status "${label}.bytes" "$(stat -c %s "${output}")"
    fi
}

bounded_binary_file() {
    local source output status_output label limit partial error_partial source_bytes bytes command_status
    source=$1
    output=$2
    status_output=$3
    label=$4
    limit=$5
    partial=${output}.partial
    error_partial=${status_output}.partial

    if [ ! -f "${source}" ] || [ -L "${source}" ]; then
        if ! printf 'status=unavailable\nsource=%s\n' "${source}" > "${status_output}"; then
            record_status "${label}.status" output_write_failed
            return 1
        fi
        record_status "${label}.status" unavailable
        return 0
    fi
    source_bytes=$(stat -c %s "${source}" 2>/dev/null)
    case "${source_bytes}" in
        ''|*[!0-9]*)
            printf '%s\n' 'status=source_stat_failed' > "${status_output}"
            record_status "${label}.status" source_stat_failed
            return 1
            ;;
    esac
    timeout -k 1 3 head -c "${limit}" "${source}" > "${partial}" 2> "${error_partial}"
    command_status=$?
    if [ "${command_status}" -ne 0 ]; then
        rm -f "${partial}"
        if ! {
            printf 'status=read_failed\ncommand_status=%s\n' "${command_status}"
            head -c 4096 "${error_partial}"
        } > "${status_output}"; then
            rm -f "${error_partial}"
            record_status "${label}.status" output_write_failed
            return 1
        fi
        rm -f "${error_partial}"
        record_status "${label}.status" read_failed
        return 1
    fi
    rm -f "${error_partial}"
    if ! mv "${partial}" "${output}"; then
        printf '%s\n' 'status=output_move_failed' > "${status_output}"
        record_status "${label}.status" output_move_failed
        return 1
    fi
    bytes=$(stat -c %s "${output}" 2>/dev/null)
    case "${bytes}" in
        ''|*[!0-9]*)
            printf '%s\n' 'status=output_stat_failed' > "${status_output}"
            record_status "${label}.status" output_stat_failed
            return 1
            ;;
    esac
    if ! {
        printf '%s\n' 'status=captured_bounded'
        printf 'source_bytes=%s\ncaptured_bytes=%s\n' "${source_bytes}" "${bytes}"
        if [ "${source_bytes}" -gt "${limit}" ]; then
            printf '%s\n' 'truncated=true'
        else
            printf '%s\n' 'truncated=false'
        fi
    } > "${status_output}"; then
        record_status "${label}.status" output_write_failed
        return 1
    fi
    record_status "${label}.status" captured_bounded
    record_status "${label}.bytes" "${bytes}"
}

capture_sample() {
    local sample sample_dir
    sample=$1
    sample_dir=${CAPTURE_DIR}/${sample}
    if ! mkdir "${sample_dir}"; then
        record_status "${sample}.status" directory_create_failed
        return 1
    fi
    record_status "${sample}.started_utc" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"

    bounded_command "${sample_dir}/dmesg.txt" "${sample}.dmesg" \
        "${MAX_DMESG_BYTES}" 5 dmesg
    bounded_command "${sample_dir}/logcat.txt" "${sample}.logcat" \
        "${MAX_LOGCAT_BYTES}" 8 logcat -b all -d -v threadtime
    bounded_command "${sample_dir}/drm.txt" "${sample}.drm" \
        "${MAX_DRM_BYTES}" 5 /system/bin/sh "${SELF}" --emit-drm-state
    bounded_command "${sample_dir}/properties.txt" "${sample}.properties" \
        "${MAX_PROPERTIES_BYTES}" 3 /system/bin/sh "${SELF}" --emit-selected-properties
    bounded_file /proc/cmdline "${sample_dir}/cmdline.txt" \
        "${sample}.cmdline" "${MAX_CMDLINE_BYTES}"
    bounded_file /proc/meminfo "${sample_dir}/meminfo.txt" \
        "${sample}.meminfo" "${MAX_MEMINFO_BYTES}"
    bounded_file /sys/kernel/debug/devices_deferred "${sample_dir}/devices_deferred.txt" \
        "${sample}.devices_deferred" "${MAX_DEFERRED_BYTES}"
    bounded_file /proc/iomem "${sample_dir}/iomem.txt" \
        "${sample}.iomem" "${MAX_IOMEM_BYTES}"
    bounded_file /proc/interrupts "${sample_dir}/interrupts.txt" \
        "${sample}.interrupts" "${MAX_INTERRUPTS_BYTES}"
    bounded_file /proc/modules "${sample_dir}/modules.txt" \
        "${sample}.modules" "${MAX_MODULES_BYTES}"
    bounded_command "${sample_dir}/uname.txt" "${sample}.uname" \
        "${MAX_UNAME_BYTES}" 3 uname -a
    record_status "${sample}.completed_utc" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}

capture_size() {
    local total file size
    total=0
    for file in \
        "${CAPTURE_DIR}"/common/* \
        "${CAPTURE_DIR}"/immediate/* \
        "${CAPTURE_DIR}"/after-30-seconds/* \
        "${CAPTURE_DIR}"/status.txt \
        "${CAPTURE_DIR}"/manifest.txt \
        "${CAPTURE_DIR}"/SHA256SUMS; do
        if [ -f "${file}" ] && [ ! -L "${file}" ]; then
            size=$(stat -c %s "${file}" 2>/dev/null)
            case "${size}" in
                ''|*[!0-9]*) return 1 ;;
            esac
            total=$((total + size))
        fi
    done
    printf '%s\n' "${total}"
}

make_checksums() {
    if [ -e "${CAPTURE_DIR}/SHA256SUMS" ] || [ -L "${CAPTURE_DIR}/SHA256SUMS" ]; then
        return 1
    fi
    (
        cd "${CAPTURE_DIR}" || exit 1
        set -- \
            common/device-tree-status.txt \
            immediate/*.txt \
            after-30-seconds/*.txt \
            status.txt \
            manifest.txt
        if [ -f common/device-tree.dtb ] && [ ! -L common/device-tree.dtb ]; then
            set -- "$@" common/device-tree.dtb
        elif [ -e common/device-tree.dtb ] || [ -L common/device-tree.dtb ]; then
            exit 1
        fi
        timeout -k 2 20 sha256sum "$@" > SHA256SUMS.partial || exit 1
        mv SHA256SUMS.partial SHA256SUMS
    )
}

copy_capture_file() {
    local relative source destination
    relative=$1
    source=${CAPTURE_DIR}/${relative}
    destination=${EXPORT_DIR}/${relative}
    if [ ! -f "${source}" ] || [ -L "${source}" ] ||
       [ -e "${destination}" ] || [ -L "${destination}" ]; then
        return 1
    fi
    cp "${source}" "${destination}"
}

mounted=0
cleanup_mount() {
    if [ "${mounted}" = 1 ]; then
        sync
        if umount "${BOOT_MOUNT}"; then
            mounted=0
        fi
    fi
}

# Invoked by the signal traps installed after the boot partition is mounted.
# shellcheck disable=SC2329
abort_export() {
    record_export_status status interrupted
    cleanup_mount
    trap - EXIT HUP INT TERM
    exit 1
}

export_capture() {
    local relative mount_status
    if [ ! -b "${BOOT_DEVICE}" ]; then
        record_export_status status boot_device_unavailable
        return 1
    fi
    if [ -L "${BOOT_MOUNT}" ]; then
        record_export_status status refused_symlink_mountpoint
        return 1
    fi
    if [ ! -r /proc/mounts ]; then
        record_export_status status mount_table_unavailable
        return 1
    fi
    grep -F -q " ${BOOT_MOUNT} " /proc/mounts
    mount_status=$?
    case "${mount_status}" in
        0)
            record_export_status status refused_existing_mount
            return 1
            ;;
        1)
            ;;
        *)
            record_export_status status mount_table_read_failed
            return 1
            ;;
    esac
    if [ ! -d "${BOOT_MOUNT}" ] && ! mkdir "${BOOT_MOUNT}"; then
        record_export_status status mountpoint_create_failed
        return 1
    fi
    if ! mount -t vfat -o rw,nosuid,nodev,noexec "${BOOT_DEVICE}" "${BOOT_MOUNT}"; then
        record_export_status status boot_mount_failed
        return 1
    fi
    mounted=1
    trap cleanup_mount EXIT
    trap abort_export HUP INT TERM

    if [ -e "${EXPORT_DIR}" ] || [ -L "${EXPORT_DIR}" ]; then
        record_export_status status refused_existing_export
        return 1
    fi
    if ! mkdir "${EXPORT_DIR}" ||
       ! mkdir "${EXPORT_DIR}/common" "${EXPORT_DIR}/immediate" \
           "${EXPORT_DIR}/after-30-seconds"; then
        record_export_status status export_directory_create_failed
        return 1
    fi

    for relative in \
        common/device-tree-status.txt \
        immediate/dmesg.txt immediate/logcat.txt immediate/drm.txt \
        immediate/properties.txt immediate/cmdline.txt immediate/meminfo.txt \
        immediate/devices_deferred.txt immediate/iomem.txt immediate/interrupts.txt \
        immediate/modules.txt immediate/uname.txt \
        after-30-seconds/dmesg.txt after-30-seconds/logcat.txt \
        after-30-seconds/drm.txt after-30-seconds/properties.txt \
        after-30-seconds/cmdline.txt after-30-seconds/meminfo.txt \
        after-30-seconds/devices_deferred.txt after-30-seconds/iomem.txt \
        after-30-seconds/interrupts.txt after-30-seconds/modules.txt \
        after-30-seconds/uname.txt \
        status.txt manifest.txt SHA256SUMS; do
        if ! copy_capture_file "${relative}"; then
            record_export_status status export_copy_failed
            record_export_status failed_relative_path "${relative}"
            return 1
        fi
    done
    if [ -f "${CAPTURE_DIR}/common/device-tree.dtb" ] &&
       [ ! -L "${CAPTURE_DIR}/common/device-tree.dtb" ]; then
        if ! copy_capture_file common/device-tree.dtb; then
            record_export_status status export_fdt_copy_failed
            return 1
        fi
    elif [ -e "${CAPTURE_DIR}/common/device-tree.dtb" ] ||
         [ -L "${CAPTURE_DIR}/common/device-tree.dtb" ]; then
        record_export_status status refused_invalid_fdt_source
        return 1
    fi

    if [ -e "${EXPORT_DIR}/COMPLETE.txt" ] || [ -L "${EXPORT_DIR}/COMPLETE.txt" ]; then
        record_export_status status refused_existing_complete_marker
        return 1
    fi
    if ! printf '%s\n' \
        'riffboot_diagnostics_export_complete=true' \
        'verify_with=sha256sum -c SHA256SUMS' > "${EXPORT_DIR}/COMPLETE.txt"; then
        record_export_status status complete_marker_write_failed
        return 1
    fi
    if ! sync; then
        record_export_status status boot_sync_failed
        return 1
    fi
    if ! umount "${BOOT_MOUNT}"; then
        record_export_status status boot_unmount_failed
        return 1
    fi
    mounted=0
    record_export_status status complete
    record_export_status completed_utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    return 0
}

if [ "${1-}" = "--export-existing-capture" ]; then
    if export_capture; then
        exit 0
    fi
    cleanup_mount
    exit 1
fi

# Main one-shot collection starts here.
if [ -L "${STATE_ROOT}" ]; then
    exit 1
fi
if [ ! -d "${STATE_ROOT}" ] && ! mkdir "${STATE_ROOT}"; then
    exit 1
fi
chmod 0700 "${STATE_ROOT}"
if [ -e "${CAPTURE_DIR}" ] || [ -L "${CAPTURE_DIR}" ]; then
    if [ -L "${CAPTURE_DIR}" ]; then
        record_export_status status refused_symlink_capture
    else
        record_export_status status refused_existing_capture
    fi
    exit 0
fi
if ! mkdir "${CAPTURE_DIR}"; then
    exit 1
fi
chmod 0700 "${CAPTURE_DIR}"
: > "${STATUS_FILE}"
record_status collector_version 1
record_status collection_started_utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"

if ! mkdir "${CAPTURE_DIR}/common"; then
    record_status collection_status common_directory_create_failed
    exit 1
fi
bounded_binary_file /sys/firmware/fdt \
    "${CAPTURE_DIR}/common/device-tree.dtb" \
    "${CAPTURE_DIR}/common/device-tree-status.txt" \
    common.device_tree "${MAX_FDT_BYTES}"

capture_sample immediate
record_status sample_delay_seconds "${SAMPLE_DELAY_SECONDS}"
sleep "${SAMPLE_DELAY_SECONDS}"
capture_sample after-30-seconds
record_status collection_status complete

payload_bytes=$(capture_size)
case "${payload_bytes}" in
    ''|*[!0-9]*)
        record_status collection_status size_calculation_failed
        exit 1
        ;;
esac
if ! cat > "${CAPTURE_DIR}/manifest.txt" <<EOF
riffboot_diagnostics_collection_complete=true
collector_version=1
sample_count=2
sample_delay_seconds=${SAMPLE_DELAY_SECONDS}
payload_bytes_before_manifest=${payload_bytes}
maximum_export_bytes=${MAX_EXPORT_BYTES}
maximum_timeout_budget_seconds=${MAX_TIMEOUT_BUDGET_SECONDS}
collection_completed_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF
then
    record_export_status collection_status manifest_write_failed
    exit 1
fi
if ! make_checksums; then
    record_export_status collection_status checksum_creation_failed
    exit 1
fi
capture_bytes=$(capture_size)
case "${capture_bytes}" in
    ''|*[!0-9]*)
        record_export_status collection_status final_size_calculation_failed
        exit 1
        ;;
esac
if [ "${capture_bytes}" -gt "$((MAX_EXPORT_BYTES - EXPORT_MARKER_RESERVE_BYTES))" ]; then
    record_export_status collection_status export_size_limit_exceeded
    record_export_status capture_bytes "${capture_bytes}"
    exit 1
fi
record_export_status capture_bytes "${capture_bytes}"
if timeout -k 5 60 /system/bin/sh "${SELF}" --export-existing-capture; then
    exit 0
fi
record_export_status status export_process_failed_or_timed_out
exit 1
