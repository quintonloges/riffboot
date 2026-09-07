#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
if [[ -z ${JAVA_HOME:-} && -x "$root/.tools/jdk/bin/javac" ]]; then
    export JAVA_HOME="$root/.tools/jdk"
fi
if [[ -n ${JAVA_HOME:-} ]]; then
    export PATH="$JAVA_HOME/bin:$PATH"
fi
if [[ -x "$root/.tools/shellcheck-v0.11.0/shellcheck" ]]; then
    export PATH="$root/.tools/shellcheck-v0.11.0:$PATH"
fi
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 scripts/update-upstream.py
while IFS= read -r -d '' script; do
    bash -n "$script"
done < <(find scripts tests product/diagnostics -name '*.sh' -print0)
if command -v shellcheck >/dev/null 2>&1; then
    while IFS= read -r -d '' script; do
        shellcheck -x -P SCRIPTDIR "$script"
    done < <(find scripts tests product/diagnostics -name '*.sh' -print0)
else
    echo 'SKIP: shellcheck is not installed (CI requires it).'
fi
if ! command -v javac >/dev/null 2>&1; then
    echo 'ERROR: Java tests require JDK 17 or later; see docs/BUILD.md.' >&2
    exit 1
fi
for suite in tests/*/run.sh; do
    [[ -f "$suite" ]] || continue
    bash "$suite"
done
echo 'Repository and host Java checks passed. No hardware test is implied.'
