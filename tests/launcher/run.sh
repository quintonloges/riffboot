#!/bin/sh
set -eu

repo_root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
classes_dir=$(mktemp -d)
trap 'rm -rf "$classes_dir"' EXIT HUP INT TERM

javac_cmd=${JAVAC:-javac}
java_cmd=${JAVA:-java}

"$javac_cmd" -d "$classes_dir" \
    "$repo_root/apps/launcher/src/org/riffboot/launcher/BootPolicy.java" \
    "$repo_root/apps/launcher/src/org/riffboot/launcher/ReleaseVersion.java" \
    "$repo_root/apps/launcher/src/org/riffboot/launcher/SafeDownloader.java" \
    "$repo_root/apps/launcher/src/org/riffboot/launcher/provider/ReleaseMetadata.java" \
    "$repo_root/apps/launcher/src/org/riffboot/launcher/provider/CloneHeroProvider.java" \
    "$repo_root/tests/launcher/PolicyAndMetadataTest.java"
"$java_cmd" -cp "$classes_dir" org.riffboot.launcher.PolicyAndMetadataTest \
    "$repo_root/apps/launcher/assets/clonehero-release.properties"
