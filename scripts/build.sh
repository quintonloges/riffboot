#!/usr/bin/env bash

set -Eeuo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/lib/common.sh
source "${script_dir}/lib/common.sh"
# shellcheck source=scripts/lib/preflight.sh
source "${script_dir}/lib/preflight.sh"

workspace="$(riffboot_default_workspace)"
jobs="$(riffboot_default_jobs)"
variant="user"
boot_media="usb"
compatibility=0
diagnostics=0
skip_image=0
variant_set=0
boot_media_set=0
check_only=0
dry_run=0
allow_low_memory="${RIFFBOOT_ALLOW_LOW_MEMORY:-0}"
allow_dirty=0
repack_ramdisk=""
ramdisk_sha256=""
boot_output_dir=""

usage() {
    printf '%s\n' \
        'Usage: scripts/build.sh [options]' \
        '' \
        'Options:' \
        '  --workspace PATH       initialized AOSP workspace' \
        '  --jobs N               parallel build jobs' \
        '  --variant TYPE         user (default) or userdebug' \
        '  --boot-media TYPE      usb (default) or sd' \
        '  --compatibility        build untouched aosp_rpi5 userdebug gate' \
        '  --diagnostics          build SD userdebug gate with offline boot logging' \
        '  --no-image             build partition images without raw image/release' \
        '  --repack-boot RAMDISK   rebuild only FAT boot using an existing matching ramdisk' \
        '  --ramdisk-sha256 HASH   required digest of the verified ramdisk to reuse' \
        '  --boot-output-dir PATH new directory for --repack-boot artifacts' \
        '  --allow-low-memory     allow less than 32 GiB RAM+swap' \
        '  --allow-dirty          permit dirty source trees for a development build' \
        '  --check                report readiness without building' \
        '  --dry-run              print the selected build commands' \
        '  -h, --help             show this help'
}

while (($#)); do
    case "$1" in
        --workspace) [[ $# -ge 2 ]] || riffboot_die '--workspace requires a path'; workspace="$2"; shift 2 ;;
        --jobs) [[ $# -ge 2 ]] || riffboot_die '--jobs requires a number'; jobs="$2"; shift 2 ;;
        --variant) [[ $# -ge 2 ]] || riffboot_die '--variant requires a value'; variant="$2"; variant_set=1; shift 2 ;;
        --boot-media) [[ $# -ge 2 ]] || riffboot_die '--boot-media requires a value'; boot_media="$2"; boot_media_set=1; shift 2 ;;
        --compatibility) compatibility=1; shift ;;
        --diagnostics) diagnostics=1; shift ;;
        --no-image|--skip-image) skip_image=1; shift ;;
        --repack-boot) [[ $# -ge 2 ]] || riffboot_die '--repack-boot requires a ramdisk'; repack_ramdisk="$2"; shift 2 ;;
        --ramdisk-sha256) [[ $# -ge 2 ]] || riffboot_die '--ramdisk-sha256 requires a hash'; ramdisk_sha256="$2"; shift 2 ;;
        --boot-output-dir) [[ $# -ge 2 ]] || riffboot_die '--boot-output-dir requires a path'; boot_output_dir="$2"; shift 2 ;;
        --allow-low-memory) allow_low_memory=1; shift ;;
        --allow-dirty) allow_dirty=1; shift ;;
        --check) check_only=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) riffboot_die "unknown option: $1" ;;
    esac
done

riffboot_require_positive_integer '--jobs' "${jobs}"
[[ "${variant}" == "user" || "${variant}" == "userdebug" ]] || \
    riffboot_die '--variant must be user or userdebug'
[[ "${boot_media}" == "usb" || "${boot_media}" == "sd" ]] || \
    riffboot_die '--boot-media must be usb or sd'
workspace="$(realpath -m "${workspace}")"

((compatibility && diagnostics)) && riffboot_die '--compatibility and --diagnostics are separate products'
if ((compatibility || diagnostics)); then
    diagnostic_flag=--compatibility
    ((diagnostics)) && diagnostic_flag=--diagnostics
    if ((variant_set)) && [[ "${variant}" != "userdebug" ]]; then
        riffboot_die "${diagnostic_flag} only supports --variant userdebug"
    fi
    if ((boot_media_set)) && [[ "${boot_media}" != "sd" ]]; then
        riffboot_die "${diagnostic_flag} only supports --boot-media sd"
    fi
    variant=userdebug
    boot_media=sd
    if ((diagnostics)); then
        product="riffboot_rpi5_diagnostics"
        artifact_name="riffboot-diagnostics-rpi5"
    else
        product="aosp_rpi5"
        artifact_name="riffboot-compatibility-rpi5"
    fi
elif [[ "${boot_media}" == "sd" ]]; then
    product="riffboot_rpi5_sd"
    artifact_name="riffboot-rpi5-sd"
else
    product="riffboot_rpi5"
    artifact_name="riffboot-rpi5"
fi
lunch_target="${product}-cp2a-${variant}"

if [[ -n "${repack_ramdisk}" ]]; then
    [[ -n "${boot_output_dir}" ]] || riffboot_die '--repack-boot requires --boot-output-dir (a new directory)'
    [[ "${ramdisk_sha256}" =~ ^[0-9a-f]{64}$ ]] || riffboot_die '--repack-boot requires --ramdisk-sha256 (a verified SHA-256)'
    ((skip_image == 0)) || riffboot_die '--repack-boot and --no-image are separate operations'
    repack_ramdisk="$(realpath -m "${repack_ramdisk}")"
    boot_output_dir="$(realpath -m "${boot_output_dir}")"
elif [[ -n "${boot_output_dir}" || -n "${ramdisk_sha256}" ]]; then
    riffboot_die '--boot-output-dir and --ramdisk-sha256 require --repack-boot'
fi

if ((dry_run)); then
    printf 'workspace=%q\n' "${workspace}"
    if [[ -n "${repack_ramdisk}" ]]; then
        printf '%q --workspace %q --ramdisk %q --ramdisk-sha256 %q --output-dir %q --product %q --source-manifest <resolved-manifest> --workspace-dirty <verified-state>\n' \
            "${script_dir}/rebuild-boot.py" "${workspace}" "${repack_ramdisk}" "${ramdisk_sha256}" "${boot_output_dir}" "${product}"
        exit 0
    fi
    printf 'source build/envsetup.sh\n'
    printf 'lunch %q\n' "${lunch_target}"
    printf 'RIFFBOOT_VERSION=%q DISABLE_AUTO_INSTALLCLEAN=true m -j%q bootimage systemimage vendorimage\n' \
        "$(tr -d '[:space:]' < "${RIFFBOOT_ROOT}/VERSION")" "${jobs}"
    if ((!skip_image)); then
        printf 'bash -e -o pipefail ./rpi5-mkimg.sh\n'
        printf '%q --workspace %q --image <generated-image> --artifact-name %q --product %q --variant %q --boot-media %q\n' \
            "${script_dir}/release.sh" "${workspace}" "${artifact_name}" "${product}" "${variant}" "${boot_media}"
    fi
    exit 0
fi

need_image_tools=$((skip_image ? 0 : 1))
[[ -z "${repack_ramdisk}" ]] || need_image_tools=0
preflight_failed=0
if [[ -n "${repack_ramdisk}" ]]; then
    riffboot_check_commands 'boot repack tools' bash git python3 rsync make sha256sum mkfs.fat mcopy fsck.fat || preflight_failed=1
    [[ -f "${repack_ramdisk}" && -s "${repack_ramdisk}" ]] || riffboot_die 'repack ramdisk is missing or empty'
    [[ ! -e "${boot_output_dir}" && ! -L "${boot_output_dir}" ]] || riffboot_die 'boot output directory already exists'
    [[ "$(sha256sum "${repack_ramdisk}" | awk '{print $1}')" == "${ramdisk_sha256}" ]] || riffboot_die 'repack ramdisk SHA-256 mismatch'
else
    riffboot_check_build_host "${workspace}" "${need_image_tools}" "${allow_low_memory}" || preflight_failed=1
    riffboot_check_commands 'boot partition tools' mkfs.fat mcopy || preflight_failed=1
fi
if [[ ! -f "${workspace}/build/envsetup.sh" ]]; then
    riffboot_warn "${workspace} is not a synced AOSP workspace; run scripts/bootstrap.sh first"
    preflight_failed=1
fi
if [[ ! -f "${workspace}/.repo/local_manifests/raspberry-vanilla.xml" ]]; then
    riffboot_warn 'the pinned Raspberry Vanilla local manifest is not installed in the workspace'
    preflight_failed=1
fi
if ((check_only)); then
    if ((preflight_failed == 0)); then
        resolved_check="$(mktemp /tmp/riffboot-manifest-check.XXXXXX.xml)"
        trap 'rm -f "${resolved_check}"' EXIT
        riffboot_verify_workspace "${workspace}" "${allow_dirty}" "${resolved_check}" || preflight_failed=1
        "${script_dir}/check-controller-support.py" --workspace "${workspace}" || preflight_failed=1
    fi
    ((preflight_failed == 0)) || riffboot_die 'workspace preflight failed'
    riffboot_log "build preflight passed for ${lunch_target}"
    exit 0
fi
((preflight_failed == 0)) || riffboot_die 'workspace preflight failed'

if ((!allow_dirty)) && [[ -n "$(git -C "${RIFFBOOT_ROOT}" status --porcelain --untracked-files=normal)" ]]; then
    riffboot_die 'RiffBoot source is dirty; commit reviewed changes or use --allow-dirty for development'
fi

"${script_dir}/lib/apply-patches.sh" "${workspace}"
riffboot_stage_source_tree "${workspace}"
resolved_check="$(mktemp /tmp/riffboot-manifest-check.XXXXXX.xml)"
trap 'rm -f "${resolved_check}"' EXIT
riffboot_verify_workspace "${workspace}" "${allow_dirty}" "${resolved_check}" || \
    riffboot_die 'workspace revisions or cleanliness do not match the committed pins'
"${script_dir}/check-controller-support.py" --workspace "${workspace}"
if [[ -n "${repack_ramdisk}" ]]; then
    "${script_dir}/rebuild-boot.py" --workspace "${workspace}" \
        --ramdisk "${repack_ramdisk}" --ramdisk-sha256 "${ramdisk_sha256}" \
        --output-dir "${boot_output_dir}" --product "${product}" \
        --source-manifest "${resolved_check}" --workspace-dirty "${RIFFBOOT_WORKSPACE_DIRTY}"
    exit 0
fi
rm -f "${resolved_check}"
trap - EXIT

version="$(tr -d '[:space:]' < "${RIFFBOOT_ROOT}/VERSION")"
export RIFFBOOT_VERSION="${version}"
cd "${workspace}"
set +u
# shellcheck disable=SC1091
source build/envsetup.sh
lunch "${lunch_target}"
# Keep the standard Soong/Ninja dependency graph incremental across wrapper runs.
# AOSP's automatic installclean is intentionally disabled; explicit clean targets
# remain available when a clean build is actually required.
DISABLE_AUTO_INSTALLCLEAN=true m -j"${jobs}" bootimage systemimage vendorimage
set -u

controller_args=(--workspace "${workspace}" --boot-image "${ANDROID_PRODUCT_OUT}/boot.img")
((compatibility)) || controller_args+=(--require-cma)
"${script_dir}/check-controller-support.py" "${controller_args[@]}"

if ((skip_image)); then
    riffboot_log "partition images built in ${ANDROID_PRODUCT_OUT}"
    exit 0
fi

raw_target="${TARGET_PRODUCT#aosp_}"
image_marker="$(mktemp "${ANDROID_PRODUCT_OUT}/.riffboot-image-start.XXXXXX")"
trap 'rm -f "${image_marker}"' EXIT
# The pinned upstream script does not enable errexit itself. Stop if fdisk,
# dd or mkfs fails, instead of packaging an incomplete disk with a success code.
bash -e -o pipefail ./rpi5-mkimg.sh
mapfile -t raw_candidates < <(
    find "${ANDROID_PRODUCT_OUT}" -maxdepth 1 -type f \
        -name "RaspberryVanillaAOSP17-*-${raw_target}.img" -newer "${image_marker}" -print
)
rm -f "${image_marker}"
trap - EXIT
((${#raw_candidates[@]} == 1)) || \
    riffboot_die "expected one new upstream image for ${raw_target}, found ${#raw_candidates[@]}"
raw_image="${raw_candidates[0]}"

release_args=(
    --workspace "${workspace}"
    --image "${raw_image}"
    --artifact-name "${artifact_name}"
    --product "${product}"
    --variant "${variant}"
    --boot-media "${boot_media}"
)
if ((allow_dirty)); then
    release_args+=(--allow-dirty)
fi
"${script_dir}/release.sh" "${release_args[@]}"
