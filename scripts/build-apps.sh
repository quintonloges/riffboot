#!/usr/bin/env bash
# Compile and package development APKs without syncing the complete AOSP tree.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
exec python3 "$root/scripts/build-apps.py" "$@"
