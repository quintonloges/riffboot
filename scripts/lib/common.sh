#!/usr/bin/env bash

set -Eeuo pipefail

RIFFBOOT_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
RIFFBOOT_ROOT="$(cd "${RIFFBOOT_SCRIPT_DIR}/.." && pwd -P)"
RIFFBOOT_PINS_FILE="${RIFFBOOT_ROOT}/manifest/pins.json"

riffboot_log() {
    printf 'riffboot: %s\n' "$*"
}

riffboot_warn() {
    printf 'riffboot: warning: %s\n' "$*" >&2
}

riffboot_die() {
    printf 'riffboot: error: %s\n' "$*" >&2
    exit 1
}

riffboot_default_workspace() {
    printf '%s\n' "${RIFFBOOT_WORKSPACE:-${RIFFBOOT_ROOT}/.work/aosp}"
}

riffboot_default_jobs() {
    if command -v nproc >/dev/null 2>&1; then
        nproc
    else
        printf '8\n'
    fi
}

riffboot_pin() {
    local expression="$1"
    python3 -c 'import json,sys
value=json.load(open(sys.argv[1], encoding="utf-8"))
for key in sys.argv[2].split("."):
    value=value[key]
print(value)' "${RIFFBOOT_PINS_FILE}" "${expression}"
}

riffboot_require_positive_integer() {
    [[ "$2" =~ ^[1-9][0-9]*$ ]] || riffboot_die "$1 must be a positive integer (got '$2')"
}

riffboot_source_input_digest() {
    (
        cd "${RIFFBOOT_ROOT}"
        {
            find apps product overlays patches -type f -print0
            printf 'Android.bp\0LICENSE\0NOTICE\0VERSION\0manifest/kernel.json\0'
        } | sort -z | xargs -0 sha256sum | sha256sum | awk '{print $1}'
    )
}

riffboot_stage_source_tree() {
    local workspace="$1"
    local destination="${workspace}/vendor/riffboot"
    local marker="${destination}/.riffboot-managed"
    local source_digest
    local entry

    mkdir -p "${workspace}/vendor"
    if [[ -e "${destination}" || -L "${destination}" ]]; then
        [[ -d "${destination}" && ! -L "${destination}" ]] || \
            riffboot_die "${destination} exists but is not a managed directory"
        [[ -f "${marker}" ]] || \
            riffboot_die "${destination} is missing its RiffBoot ownership marker"
        grep -qx 'RIFFBOOT_MANAGED_TREE_V1' "${marker}" || \
            riffboot_die "${destination} has an invalid RiffBoot ownership marker"
    else
        mkdir "${destination}"
    fi

    shopt -s nullglob dotglob
    for entry in "${destination}"/*; do
        case "$(basename "${entry}")" in
            .riffboot-managed|Android.bp|LICENSE|NOTICE|VERSION|apps|overlays|product) ;;
            *) riffboot_die "unexpected entry in managed source tree: ${entry}" ;;
        esac
    done
    shopt -u nullglob dotglob

    # Snapshot only build inputs. This avoids a symlink cycle through .work/aosp
    # and keeps Soong away from host tools, docs, tests and repository metadata.
    mkdir -p "${destination}/apps" "${destination}/product" "${destination}/overlays"
    rsync --archive --delete "${RIFFBOOT_ROOT}/apps/" "${destination}/apps/"
    rsync --archive --delete "${RIFFBOOT_ROOT}/product/" "${destination}/product/"
    rsync --archive --delete "${RIFFBOOT_ROOT}/overlays/" "${destination}/overlays/"
    install -m 0644 "${RIFFBOOT_ROOT}/Android.bp" "${destination}/Android.bp"
    install -m 0644 "${RIFFBOOT_ROOT}/LICENSE" "${destination}/LICENSE"
    install -m 0644 "${RIFFBOOT_ROOT}/NOTICE" "${destination}/NOTICE"
    install -m 0644 "${RIFFBOOT_ROOT}/VERSION" "${destination}/VERSION"
    source_digest="$(riffboot_source_input_digest)"
    {
        printf 'RIFFBOOT_MANAGED_TREE_V1\n'
        printf 'source_digest=%s\n' "${source_digest}"
    } > "${marker}"
}

riffboot_verify_local_manifests() {
    local workspace="$1"
    local local_manifest
    local failed=0

    [[ -d "${workspace}/.repo/local_manifests" ]] || {
        riffboot_warn "${workspace} has no local manifest directory"
        return 1
    }
    shopt -s nullglob
    for local_manifest in "${workspace}/.repo/local_manifests/"*.xml; do
        case "$(basename "${local_manifest}")" in
            raspberry-vanilla.xml|remove-projects.xml) ;;
            *) riffboot_warn "unexpected local manifest: ${local_manifest}"; failed=1 ;;
        esac
    done
    shopt -u nullglob
    cmp -s "${RIFFBOOT_ROOT}/manifest/raspberry-vanilla.xml" \
        "${workspace}/.repo/local_manifests/raspberry-vanilla.xml" || {
        riffboot_warn 'installed Raspberry Vanilla manifest differs from the committed pin manifest'
        failed=1
    }
    cmp -s "${RIFFBOOT_ROOT}/manifest/remove-projects.xml" \
        "${workspace}/.repo/local_manifests/remove-projects.xml" || {
        riffboot_warn 'installed remove-projects manifest differs from the committed manifest'
        failed=1
    }
    return "${failed}"
}

riffboot_verify_workspace() {
    local workspace="$1"
    local allow_dirty="$2"
    local resolved_manifest="$3"
    local expected_manifest_revision
    local actual_manifest_revision
    local expected_repo_revision
    local actual_repo_revision
    local manifest_dirty
    local repo_tool_dirty
    local repo_command="${RIFFBOOT_ROOT}/.work/tools/repo"
    local repo_hash
    local revision_failures
    local dirty_projects

    [[ -x "${repo_command}" ]] || riffboot_die "pinned repo launcher missing; run scripts/bootstrap.sh"
    repo_hash="$(sha256sum "${repo_command}" | awk '{print $1}')"
    [[ "${repo_hash}" == "$(riffboot_pin repo_tool.sha256)" ]] || \
        riffboot_die 'local repo launcher does not match manifest/pins.json'
    riffboot_verify_local_manifests "${workspace}" || return 1
    [[ -d "${workspace}/.repo/manifests/.git" ]] || {
        riffboot_warn "${workspace} is not an initialized repo workspace"
        return 1
    }
    expected_manifest_revision="$(riffboot_pin aosp.manifest_revision)"
    actual_manifest_revision="$(git -C "${workspace}/.repo/manifests" rev-parse HEAD)"
    [[ "${actual_manifest_revision}" == "${expected_manifest_revision}" ]] || {
        riffboot_warn "AOSP manifest is ${actual_manifest_revision}, expected ${expected_manifest_revision}"
        return 1
    }
    expected_repo_revision="$(git -C "${workspace}/.repo/repo" rev-parse "$(riffboot_pin repo_tool.version)^{commit}")"
    actual_repo_revision="$(git -C "${workspace}/.repo/repo" rev-parse HEAD)"
    [[ "${actual_repo_revision}" == "${expected_repo_revision}" ]] || {
        riffboot_warn "repo implementation is ${actual_repo_revision}, expected ${expected_repo_revision}"
        return 1
    }

    manifest_dirty="$(git -C "${workspace}/.repo/manifests" status --porcelain --untracked-files=normal)"
    repo_tool_dirty="$(git -C "${workspace}/.repo/repo" status --porcelain --untracked-files=normal)"
    RIFFBOOT_WORKSPACE_DIRTY=false
    if [[ -n "${manifest_dirty}" || -n "${repo_tool_dirty}" ]]; then
        # shellcheck disable=SC2034
        RIFFBOOT_WORKSPACE_DIRTY=true
        if [[ "${allow_dirty}" != "1" ]]; then
            [[ -z "${manifest_dirty}" ]] || riffboot_warn 'the AOSP manifest checkout is dirty'
            [[ -z "${repo_tool_dirty}" ]] || riffboot_warn 'the repo implementation checkout is dirty'
            return 1
        fi
        riffboot_warn 'dirty manifest/repo checkout accepted by explicit development override'
    fi

    revision_failures="$(
        cd "${workspace}"
        # shellcheck disable=SC2016
        "${repo_command}" forall -e -c '
            index=$(git rev-parse --git-path index) || exit 1
            if ! test -f "${index}"; then
                printf "%s has an incomplete checkout (missing Git index)\n" "${REPO_PATH}"
                exit 1
            fi
            actual=$(git rev-parse HEAD) || exit 1
            expected=$(git rev-parse "${REPO_RREV}^{commit}") || exit 1
            if test "${actual}" != "${expected}"; then
                printf "%s actual=%s expected=%s\n" "${REPO_PATH}" "${actual}" "${expected}"
                exit 1
            fi
        '
    )" || {
        [[ -n "${revision_failures}" ]] && printf '%s\n' "${revision_failures}" >&2
        riffboot_warn 'one or more AOSP/Raspberry Vanilla projects are missing or not at the pinned revision'
        return 1
    }

    dirty_projects="$(
        cd "${workspace}"
        # shellcheck disable=SC2016
        "${repo_command}" forall -c '
            if test -n "$(git status --porcelain --untracked-files=normal)"; then
                printf "%s\n" "${REPO_PATH}"
            fi
        '
    )"
    if [[ -n "${dirty_projects}" ]]; then
        # shellcheck disable=SC2034
        RIFFBOOT_WORKSPACE_DIRTY=true
        if [[ "${allow_dirty}" != "1" ]]; then
            printf 'riffboot: warning: dirty upstream projects:\n%s\n' "${dirty_projects}" >&2
            return 1
        fi
        riffboot_warn 'dirty upstream projects accepted by explicit development override'
    fi

    (
        cd "${workspace}"
        "${repo_command}" manifest -r -o "${resolved_manifest}"
    )
    python3 -c 'import re,sys,xml.etree.ElementTree as ET
root=ET.parse(sys.argv[1]).getroot()
projects=root.findall("project")
bad=[p.get("path", p.get("name", "?")) for p in projects if not re.fullmatch(r"[0-9a-f]{40}", p.get("revision", ""))]
if not projects or bad:
    raise SystemExit("resolved manifest has missing/non-commit revisions: " + ", ".join(bad[:10]))' \
        "${resolved_manifest}"
}
