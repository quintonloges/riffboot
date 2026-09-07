#!/usr/bin/env bash

set -Eeuo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/lib/common.sh
source "${script_dir}/lib/common.sh"
# shellcheck source=scripts/lib/preflight.sh
source "${script_dir}/lib/preflight.sh"

workspace="$(riffboot_default_workspace)"
jobs="$(riffboot_default_jobs)"
check_only=0
dry_run=0
sync_sources=1
allow_low_memory="${RIFFBOOT_ALLOW_LOW_MEMORY:-0}"

usage() {
    printf '%s\n' \
        'Usage: scripts/bootstrap.sh [options]' \
        '' \
        'Options:' \
        '  --workspace PATH     AOSP workspace (default: .work/aosp)' \
        '  --jobs N             repo sync workers (default: host CPU count)' \
        '  --no-sync            initialize manifests but do not download projects' \
        '  --allow-low-memory   allow less than 32 GiB RAM+swap' \
        '  --check              report host readiness without changing anything' \
        '  --dry-run            print the commands without changing anything' \
        '  -h, --help           show this help'
}

while (($#)); do
    case "$1" in
        --workspace) [[ $# -ge 2 ]] || riffboot_die '--workspace requires a path'; workspace="$2"; shift 2 ;;
        --jobs) [[ $# -ge 2 ]] || riffboot_die '--jobs requires a number'; jobs="$2"; shift 2 ;;
        --no-sync) sync_sources=0; shift ;;
        --allow-low-memory) allow_low_memory=1; shift ;;
        --check) check_only=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) riffboot_die "unknown option: $1" ;;
    esac
done

riffboot_require_positive_integer '--jobs' "${jobs}"
workspace="$(realpath -m "${workspace}")"

if [[ "${workspace}" == "${RIFFBOOT_ROOT}" || "${RIFFBOOT_ROOT}" == "${workspace}"/* ]]; then
    riffboot_die "the AOSP workspace cannot contain the RiffBoot source checkout"
fi

if ((dry_run)); then
    printf 'workspace=%q\n' "${workspace}"
    printf 'repo init -u %q -b %q --repo-rev=%q --partial-clone --no-use-superproject\n' \
        "$(riffboot_pin aosp.manifest_url)" "$(riffboot_pin aosp.manifest_revision)" "$(riffboot_pin repo_tool.version)"
    printf 'install manifest/{raspberry-vanilla.xml,remove-projects.xml} %q/.repo/local_manifests/\n' "${workspace}"
    if ((sync_sources)); then
        printf 'repo sync -c --no-tags --optimized-fetch --retry-fetches=4 -j %q\n' "${jobs}"
        printf '%q %q\n' "${script_dir}/lib/apply-patches.sh" "${workspace}"
        printf 'stage bounded RiffBoot build inputs -> %q/vendor/riffboot\n' "${workspace}"
    fi
    exit 0
fi

if ! riffboot_check_bootstrap_host "${workspace}" "${allow_low_memory}"; then
    riffboot_die 'bootstrap preflight failed; install the reported tools or address host capacity'
fi
if ((check_only)); then
    if [[ -x "${RIFFBOOT_ROOT}/.work/tools/repo" ]]; then
        riffboot_log "repo launcher: ${RIFFBOOT_ROOT}/.work/tools/repo"
    else
        riffboot_log 'repo launcher: will download and verify the pinned official launcher during bootstrap'
    fi
    riffboot_log "bootstrap preflight passed for ${workspace}"
    exit 0
fi

repo_command="${RIFFBOOT_ROOT}/.work/tools/repo"
repo_encoded="${repo_command}.b64"
repo_temporary="${repo_command}.tmp"
mkdir -p "$(dirname "${repo_command}")"
if [[ ! -x "${repo_command}" ]] || \
    [[ "$(sha256sum "${repo_command}" | awk '{print $1}')" != "$(riffboot_pin repo_tool.sha256)" ]]; then
    riffboot_log "downloading pinned repo launcher $(riffboot_pin repo_tool.version)"
    curl --fail --location --silent --show-error "$(riffboot_pin repo_tool.url)" --output "${repo_encoded}"
    base64 --decode "${repo_encoded}" > "${repo_temporary}"
    actual_hash="$(sha256sum "${repo_temporary}" | awk '{print $1}')"
    [[ "${actual_hash}" == "$(riffboot_pin repo_tool.sha256)" ]] || \
        riffboot_die "repo launcher checksum mismatch: ${actual_hash}"
    mv "${repo_temporary}" "${repo_command}"
    chmod 0755 "${repo_command}"
    rm -f "${repo_encoded}"
fi

mkdir -p "${workspace}"
riffboot_log "initializing pinned AOSP manifest in ${workspace}"
(
    cd "${workspace}"
    "${repo_command}" init \
        -u "$(riffboot_pin aosp.manifest_url)" \
        -b "$(riffboot_pin aosp.manifest_revision)" \
        --repo-rev="$(riffboot_pin repo_tool.version)" \
        --partial-clone \
        --no-use-superproject
)

mkdir -p "${workspace}/.repo/local_manifests"
shopt -s nullglob
for local_manifest in "${workspace}/.repo/local_manifests/"*.xml; do
    case "$(basename "${local_manifest}")" in
        raspberry-vanilla.xml|remove-projects.xml) ;;
        *) riffboot_die "unexpected local manifest ${local_manifest}; remove it for a reproducible checkout" ;;
    esac
done
shopt -u nullglob
install -m 0644 "${RIFFBOOT_ROOT}/manifest/raspberry-vanilla.xml" \
    "${workspace}/.repo/local_manifests/raspberry-vanilla.xml"
install -m 0644 "${RIFFBOOT_ROOT}/manifest/remove-projects.xml" \
    "${workspace}/.repo/local_manifests/remove-projects.xml"

if ((!sync_sources)); then
    riffboot_log 'manifest initialization complete; source sync skipped'
    exit 0
fi

riffboot_log "syncing pinned sources with ${jobs} workers"
(
    cd "${workspace}"
    # Fetch the selected release tag, not every historical tag. Reuse present
    # commit-pinned objects and let repo back off on transient HTTP failures.
    # Let other checkouts finish before reporting a failed fetch: --fail-fast
    # can interrupt partial-clone checkouts before their index is written.
    "${repo_command}" sync -c --no-tags --optimized-fetch --retry-fetches=4 -j "${jobs}"
)
"${script_dir}/lib/apply-patches.sh" "${workspace}"
riffboot_stage_source_tree "${workspace}"
riffboot_log "workspace ready: ${workspace}"
