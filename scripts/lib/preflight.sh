#!/usr/bin/env bash

riffboot_check_commands() {
    local heading="$1"
    shift
    local missing=()
    local command_name

    for command_name in "$@"; do
        command -v "${command_name}" >/dev/null 2>&1 || missing+=("${command_name}")
    done
    if ((${#missing[@]})); then
        riffboot_warn "missing ${heading}: ${missing[*]}"
        return 1
    fi
    return 0
}

riffboot_existing_path() {
    local candidate="$1"
    while [[ ! -e "${candidate}" && "${candidate}" != "/" ]]; do
        candidate="$(dirname "${candidate}")"
    done
    printf '%s\n' "${candidate}"
}

riffboot_check_host_capacity() {
    local workspace="$1"
    local allow_low_memory="$2"
    local minimum_disk_gib="$3"
    local failed=0
    local machine
    local kernel
    local capacity_path
    local available_kib
    local available_gib
    local memory_kib
    local memory_gib

    kernel="$(uname -s)"
    machine="$(uname -m)"
    [[ "${kernel}" == "Linux" ]] || {
        riffboot_warn "AOSP builds require Linux; detected ${kernel}"
        failed=1
    }
    [[ "${machine}" == "x86_64" ]] || {
        riffboot_warn "the supported AOSP build host is x86_64; detected ${machine}"
        failed=1
    }

    capacity_path="$(riffboot_existing_path "${workspace}")"
    available_kib="$(df -Pk "${capacity_path}" | awk 'NR==2 {print $4}')"
    available_gib=$((available_kib / 1024 / 1024))
    if ((available_gib < minimum_disk_gib)); then
        riffboot_warn "${capacity_path} has ${available_gib} GiB free; this operation needs approximately ${minimum_disk_gib} GiB free"
        failed=1
    fi

    memory_kib="$(awk '/^(MemTotal|SwapTotal):/ {sum += $2} END {print sum + 0}' /proc/meminfo)"
    memory_gib=$((memory_kib / 1024 / 1024))
    if ((memory_gib < 32)); then
        if [[ "${allow_low_memory}" == "1" ]]; then
            riffboot_warn "only ${memory_gib} GiB RAM+swap is available; continuing due to the low-memory override"
        else
            riffboot_warn "only ${memory_gib} GiB RAM+swap is available; use --allow-low-memory after provisioning ample swap"
            failed=1
        fi
    elif ((memory_gib < 64)); then
        riffboot_warn "${memory_gib} GiB RAM+swap is below the recommended 64 GiB; reduce --jobs if the build is killed"
    fi

    return "${failed}"
}

riffboot_check_bootstrap_host() {
    local workspace="$1"
    local allow_low_memory="$2"
    local failed=0
    local minimum_disk_gib=400
    if [[ -f "${workspace}/build/envsetup.sh" ]]; then
        minimum_disk_gib=150
    fi
    riffboot_check_commands "bootstrap tools" curl git python3 base64 sha256sum || failed=1
    riffboot_check_host_capacity "${workspace}" "${allow_low_memory}" "${minimum_disk_gib}" || failed=1
    return "${failed}"
}

riffboot_check_build_host() {
    local workspace="$1"
    local need_image_tools="$2"
    local allow_low_memory="$3"
    local failed=0

    riffboot_check_commands "AOSP build tools" \
        bash bc bison flex gcc g++ git gperf make perl python3 rsync unzip zip || failed=1
    riffboot_check_host_capacity "${workspace}" "${allow_low_memory}" 150 || failed=1

    if [[ "${need_image_tools}" == "1" ]]; then
        riffboot_check_commands "Raspberry Vanilla image tools" \
            dd fallocate fdisk kpartx losetup mkfs.ext4 sudo xz || failed=1
        if [[ ! -e /dev/loop-control ]]; then
            riffboot_warn "/dev/loop-control is unavailable; rpi5-mkimg.sh cannot create a flashable image"
            failed=1
        fi
    fi

    return "${failed}"
}
