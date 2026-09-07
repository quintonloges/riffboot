#!/usr/bin/env bash

set -Eeuo pipefail

workspace="${1:?usage: apply-patches.sh AOSP_WORKSPACE}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd "${script_dir}/../.." && pwd -P)"
series="${project_root}/patches/series"

while read -r project_path patch_path trailing; do
    [[ -z "${project_path}" || "${project_path}" == \#* ]] && continue
    [[ -z "${trailing:-}" ]] || {
        printf 'riffboot: error: malformed patches/series line: %s %s %s\n' \
            "${project_path}" "${patch_path}" "${trailing}" >&2
        exit 1
    }
    [[ "${project_path}" != /* && "${project_path}" != *..* ]] || {
        printf 'riffboot: error: unsafe patch project path: %s\n' "${project_path}" >&2
        exit 1
    }
    [[ "${patch_path}" != /* && "${patch_path}" != *..* ]] || {
        printf 'riffboot: error: unsafe patch file path: %s\n' "${patch_path}" >&2
        exit 1
    }

    checkout="${workspace}/${project_path}"
    patch_file="${project_root}/patches/${patch_path}"
    [[ -d "${checkout}/.git" || -f "${checkout}/.git" ]] || {
        printf 'riffboot: error: patch target is not a checkout: %s\n' "${checkout}" >&2
        exit 1
    }
    [[ -f "${patch_file}" ]] || {
        printf 'riffboot: error: patch file is missing: %s\n' "${patch_file}" >&2
        exit 1
    }

    if git -C "${checkout}" apply --reverse --check "${patch_file}" >/dev/null 2>&1; then
        printf 'riffboot: patch already applied: %s\n' "${patch_path}"
    elif git -C "${checkout}" apply --check "${patch_file}"; then
        git -C "${checkout}" apply "${patch_file}"
        printf 'riffboot: applied patch: %s\n' "${patch_path}"
    else
        printf 'riffboot: error: patch does not apply cleanly: %s\n' "${patch_path}" >&2
        exit 1
    fi
done < "${series}"
