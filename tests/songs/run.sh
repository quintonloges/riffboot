#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
if [[ -n "${JAVA_HOME:-}" && -x "${JAVA_HOME}/bin/javac" ]]; then
  javac_bin="${JAVA_HOME}/bin/javac"
  java_bin="${JAVA_HOME}/bin/java"
else
  javac_bin=$(command -v javac)
  java_bin=$(command -v java)
fi

work_dir=$(mktemp -d)
trap 'rm -rf "${work_dir}"' EXIT

"${javac_bin}" -d "${work_dir}" \
  "${repo_root}/apps/song-manager/src/org/riffboot/songs/ImportLimits.java" \
  "${repo_root}/apps/song-manager/src/org/riffboot/songs/PathPolicy.java" \
  "${repo_root}/apps/song-manager/src/org/riffboot/songs/PrivateNetwork.java" \
  "${repo_root}/apps/song-manager/src/org/riffboot/songs/SongStore.java" \
  "${repo_root}/apps/song-manager/src/org/riffboot/songs/LanHttpServer.java" \
  "${repo_root}/tests/songs/TestRunner.java"
"${java_bin}" -cp "${work_dir}" org.riffboot.songs.TestRunner
