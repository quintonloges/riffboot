#!/usr/bin/env bash

set -Eeuo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/lib/common.sh
source "${script_dir}/lib/common.sh"

workspace="$(riffboot_default_workspace)"
image_path=""
artifact_name="riffboot-rpi5"
product=""
variant=""
boot_media=""
output_dir="${RIFFBOOT_ROOT}/out"
force=0
check_only=0
allow_dirty=0

usage() {
    printf '%s\n' \
        'Usage: scripts/release.sh --image PATH --product NAME --variant TYPE --boot-media TYPE [options]' \
        '' \
        'Options:' \
        '  --workspace PATH       synced AOSP workspace for source provenance' \
        '  --image PATH           raw image produced by rpi5-mkimg.sh' \
        '  --product NAME         riffboot_rpi5, riffboot_rpi5_sd, riffboot_rpi5_diagnostics or aosp_rpi5' \
        '  --variant TYPE         built variant (user or userdebug)' \
        '  --boot-media TYPE      built media layout (usb or sd)' \
        '  --artifact-name NAME   filename prefix (default: riffboot-rpi5)' \
        '  --output-dir PATH      artifact directory (default: out)' \
        '  --allow-dirty          permit dirty inputs and mark a development artifact' \
        '  --force                replace an artifact with the same version' \
        '  --check                report tool readiness without releasing' \
        '  -h, --help             show this help'
}

while (($#)); do
    case "$1" in
        --workspace) [[ $# -ge 2 ]] || riffboot_die '--workspace requires a path'; workspace="$2"; shift 2 ;;
        --image) [[ $# -ge 2 ]] || riffboot_die '--image requires a path'; image_path="$2"; shift 2 ;;
        --artifact-name) [[ $# -ge 2 ]] || riffboot_die '--artifact-name requires a value'; artifact_name="$2"; shift 2 ;;
        --product) [[ $# -ge 2 ]] || riffboot_die '--product requires a value'; product="$2"; shift 2 ;;
        --variant) [[ $# -ge 2 ]] || riffboot_die '--variant requires a value'; variant="$2"; shift 2 ;;
        --boot-media) [[ $# -ge 2 ]] || riffboot_die '--boot-media requires a value'; boot_media="$2"; shift 2 ;;
        --output-dir) [[ $# -ge 2 ]] || riffboot_die '--output-dir requires a path'; output_dir="$2"; shift 2 ;;
        --allow-dirty) allow_dirty=1; shift ;;
        --force) force=1; shift ;;
        --check) check_only=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) riffboot_die "unknown option: $1" ;;
    esac
done

missing=()
for required_command in git python3 sha256sum xz mcopy; do
    command -v "${required_command}" >/dev/null 2>&1 || missing+=("${required_command}")
done
((${#missing[@]} == 0)) || riffboot_die "missing release tools: ${missing[*]}"
if ((check_only)); then
    riffboot_log 'release preflight passed'
    exit 0
fi

[[ -n "${image_path}" ]] || riffboot_die '--image is required'
[[ "${product}" == "riffboot_rpi5" || "${product}" == "riffboot_rpi5_sd" || \
   "${product}" == "riffboot_rpi5_diagnostics" || "${product}" == "aosp_rpi5" ]] || \
    riffboot_die '--product is invalid'
[[ "${variant}" == "user" || "${variant}" == "userdebug" ]] || riffboot_die '--variant is invalid'
[[ "${boot_media}" == "usb" || "${boot_media}" == "sd" ]] || riffboot_die '--boot-media is invalid'
if [[ "${product}" == "riffboot_rpi5" && "${boot_media}" != "usb" ]] || \
   [[ "${product}" != "riffboot_rpi5" && "${boot_media}" != "sd" ]]; then
    riffboot_die "product ${product} does not match boot-media ${boot_media}"
fi
if [[ ( "${product}" == "aosp_rpi5" || "${product}" == "riffboot_rpi5_diagnostics" ) && "${variant}" != "userdebug" ]]; then
    riffboot_die 'compatibility and diagnostic products must be released as userdebug'
fi
[[ "${artifact_name}" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || \
    riffboot_die '--artifact-name may contain only lowercase letters, numbers, dots and hyphens'

image_path="$(realpath "${image_path}")"
workspace="$(realpath -m "${workspace}")"
output_dir="$(realpath -m "${output_dir}")"
[[ -f "${image_path}" ]] || riffboot_die "raw image not found: ${image_path}"
case "${product}" in
    riffboot_rpi5) raw_target=riffboot_rpi5 ;;
    riffboot_rpi5_sd) raw_target=riffboot_rpi5_sd ;;
    riffboot_rpi5_diagnostics) raw_target=riffboot_rpi5_diagnostics ;;
    aosp_rpi5) raw_target=rpi5 ;;
esac
raw_name="$(basename "${image_path}")"
[[ "${raw_name}" =~ ^RaspberryVanillaAOSP17-[0-9]{8}-${raw_target}\.img$ ]] || \
    riffboot_die "raw image name does not match product ${product}: ${raw_name}"
"${script_dir}/check-image.py" "${image_path}"

version="$(tr -d '[:space:]' < "${RIFFBOOT_ROOT}/VERSION")"
[[ -n "${version}" ]] || riffboot_die 'VERSION is empty'
artifact_base="${artifact_name}-${version}"
compressed="${output_dir}/${artifact_base}.img.xz"
checksum="${compressed}.sha256"
build_info="${output_dir}/${artifact_base}.build-info.txt"
source_manifest="${output_dir}/${artifact_base}.source-manifest.xml"

if ((!force)); then
    for candidate in "${compressed}" "${checksum}" "${build_info}" "${source_manifest}"; do
        [[ ! -e "${candidate}" ]] || riffboot_die "artifact exists: ${candidate} (use --force to replace it)"
    done
fi

mkdir -p "${output_dir}"
staging_dir="$(mktemp -d "${output_dir}/.${artifact_base}.staging.XXXXXX")"
trap 'rm -rf "${staging_dir}"' EXIT
staged_compressed="${staging_dir}/$(basename "${compressed}")"
staged_checksum="${staging_dir}/$(basename "${checksum}")"
staged_build_info="${staging_dir}/$(basename "${build_info}")"
staged_manifest="${staging_dir}/$(basename "${source_manifest}")"

# Capture and verify every source revision before doing expensive compression.
riffboot_verify_workspace "${workspace}" "${allow_dirty}" "${staged_manifest}" || \
    riffboot_die 'workspace revisions or cleanliness do not match the committed pins'

riffboot_revision="$(git -C "${RIFFBOOT_ROOT}" rev-parse HEAD)"
if [[ -n "$(git -C "${RIFFBOOT_ROOT}" status --porcelain --untracked-files=normal)" ]]; then
    riffboot_dirty=true
    ((allow_dirty)) || riffboot_die 'RiffBoot source is dirty; commit it or use --allow-dirty for a development artifact'
else
    riffboot_dirty=false
fi
source_input_digest="$(riffboot_source_input_digest)"
managed_marker="${workspace}/vendor/riffboot/.riffboot-managed"
[[ -f "${managed_marker}" ]] || riffboot_die 'managed RiffBoot source snapshot is missing; build through scripts/build.sh'
grep -qx "source_digest=${source_input_digest}" "${managed_marker}" || \
    riffboot_die 'managed RiffBoot snapshot differs from the current build inputs; rebuild the image'

# The upstream raw image remains beside its partition inputs. Geometry alone
# cannot establish that assembly copied those inputs successfully.
partition_evidence="$("${script_dir}/verify-image-content.py" "${image_path}" \
    --product-out "$(dirname "${image_path}")")"
controller_args=(--workspace "${workspace}" --boot-image "$(dirname "${image_path}")/boot.img" --json)
[[ "${product}" == "aosp_rpi5" ]] || controller_args+=(--require-cma)
controller_evidence="$("${script_dir}/check-controller-support.py" "${controller_args[@]}" |
    python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin), separators=(",", ":")))')"

raw_hash="$(sha256sum "${image_path}" | awk '{print $1}')"
manifest_hash="$(sha256sum "${staged_manifest}" | awk '{print $1}')"
build_host_os="$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release 2>/dev/null | tr -d '"' | head -1)"
build_host_os="${build_host_os:-unknown}"

riffboot_log "compressing $(basename "${image_path}")"
xz -T0 -6 --stdout "${image_path}" > "${staged_compressed}"
(
    cd "${staging_dir}"
    sha256sum "$(basename "${staged_compressed}")" > "$(basename "${staged_checksum}")"
)
compressed_hash="$(awk '{print $1}' "${staged_checksum}")"

if ((allow_dirty)); then
    development_override=true
else
    development_override=false
fi
{
    printf 'riffboot_version=%s\n' "${version}"
    printf 'riffboot_revision=%s\n' "${riffboot_revision}"
    printf 'riffboot_dirty=%s\n' "${riffboot_dirty}"
    printf 'upstream_workspace_dirty=%s\n' "${RIFFBOOT_WORKSPACE_DIRTY}"
    printf 'development_override=%s\n' "${development_override}"
    printf 'source_input_sha256=%s\n' "${source_input_digest}"
    printf 'resolved_manifest_sha256=%s\n' "${manifest_hash}"
    printf 'aosp_release=%s\n' "$(riffboot_pin aosp.release)"
    printf 'aosp_manifest_revision=%s\n' "$(riffboot_pin aosp.manifest_revision)"
    printf 'raspberry_vanilla_manifest_revision=%s\n' "$(riffboot_pin raspberry_vanilla.source_manifest_revision)"
    printf 'product=%s\n' "${product}"
    printf 'variant=%s\n' "${variant}"
    printf 'boot_media=%s\n' "${boot_media}"
    printf 'reproducibility=source-pinned; upstream image timestamps, filesystem UUIDs, and test keys are not bit-reproducible\n'
    printf 'build_host=%s %s\n' "$(uname -srm)" "${build_host_os}"
    printf 'raw_image=%s\n' "${image_path}"
    printf 'raw_sha256=%s\n' "${raw_hash}"
    printf '%s\n' "${partition_evidence}"
    printf 'controller_verification=%s\n' "${controller_evidence}"
    printf 'artifact=%s\n' "$(basename "${compressed}")"
    printf 'artifact_sha256=%s\n' "${compressed_hash}"
} > "${staged_build_info}"

# No public artifact exists until validation, provenance and compression finish.
mv -f "${staged_manifest}" "${source_manifest}"
mv -f "${staged_build_info}" "${build_info}"
mv -f "${staged_compressed}" "${compressed}"
mv -f "${staged_checksum}" "${checksum}"
rmdir "${staging_dir}"
trap - EXIT

riffboot_log "artifact: ${compressed}"
riffboot_log "checksum: ${checksum}"
riffboot_log "provenance: ${build_info}"
