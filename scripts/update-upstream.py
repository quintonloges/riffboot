#!/usr/bin/env python3
"""Validate pins and deliberately refresh Raspberry Vanilla branch revisions."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET


ROOT = pathlib.Path(__file__).resolve().parents[1]
PINS_PATH = ROOT / "manifest" / "pins.json"
MANIFEST_PATH = ROOT / "manifest" / "raspberry-vanilla.xml"
GITHUB_API = "https://api.github.com/repos"
LOCAL_MANIFEST_REPOSITORY = "raspberry-vanilla/android_local_manifest"
PI4_PROJECTS = {
    "raspberry-vanilla/android_device_brcm_rpi4",
    "raspberry-vanilla/android_device_brcm_rpi4-kernel",
}


class PinError(RuntimeError):
    pass


def load_pins() -> dict:
    with PINS_PATH.open(encoding="utf-8") as stream:
        return json.load(stream)


def validate_sha(value: str, label: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise PinError(f"{label} is not a full 40-character commit: {value!r}")


def validate_local(pins: dict) -> None:
    if pins.get("schema_version") != 1:
        raise PinError("unsupported manifest/pins.json schema_version")
    validate_sha(pins["aosp"]["manifest_revision"], "AOSP manifest revision")
    validate_sha(
        pins["raspberry_vanilla"]["source_manifest_revision"],
        "Raspberry Vanilla source manifest revision",
    )

    projects = pins["raspberry_vanilla"]["projects"]
    names = [project["name"] for project in projects]
    paths = [project["path"] for project in projects]
    if len(names) != len(set(names)) or len(paths) != len(set(paths)):
        raise PinError("Raspberry Vanilla project names and paths must be unique")
    for project in projects:
        validate_sha(project["revision"], project["name"])

    root = ET.parse(MANIFEST_PATH).getroot()
    manifest_projects = {
        element.attrib["name"]: element.attrib
        for element in root.findall("project")
    }
    if set(manifest_projects) != set(names):
        missing = sorted(set(names) - set(manifest_projects))
        extra = sorted(set(manifest_projects) - set(names))
        raise PinError(f"pin/XML project mismatch; missing={missing}, extra={extra}")
    for project in projects:
        actual = manifest_projects[project["name"]]
        if actual.get("path") != project["path"]:
            raise PinError(f"path mismatch for {project['name']}")
        if actual.get("revision") != project["revision"]:
            raise PinError(f"revision mismatch for {project['name']}")


def request_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "RiffBoot-pin-tool"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except (urllib.error.URLError, TimeoutError) as error:
        raise PinError(f"unable to query {url}: {error}") from error


def request_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "RiffBoot-pin-tool"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as error:
        raise PinError(f"unable to query {url}: {error}") from error


def remote_snapshot(pins: dict) -> tuple[str, dict[str, str]]:
    branch = pins["raspberry_vanilla"]["branch"]
    source = request_json(
        f"{GITHUB_API}/{LOCAL_MANIFEST_REPOSITORY}/commits/{branch}"
    )["sha"]
    source_xml = request_text(
        "https://raw.githubusercontent.com/"
        f"{LOCAL_MANIFEST_REPOSITORY}/{source}/manifest_brcm_rpi.xml"
    )
    source_names = {
        element.attrib["name"]
        for element in ET.fromstring(source_xml).findall("project")
    } - PI4_PROJECTS
    expected_names = {
        project["name"] for project in pins["raspberry_vanilla"]["projects"]
    }
    if source_names != expected_names:
        added = sorted(source_names - expected_names)
        removed = sorted(expected_names - source_names)
        raise PinError(
            "upstream project set changed; review manifest manually before refreshing; "
            f"added={added}, removed={removed}"
        )

    revisions = {}
    for name in sorted(expected_names):
        revisions[name] = request_json(f"{GITHUB_API}/{name}/commits/{branch}")["sha"]
        validate_sha(revisions[name], name)
    return source, revisions


def replace_xml_revisions(revisions: dict[str, str]) -> None:
    text = MANIFEST_PATH.read_text(encoding="utf-8")
    for name, revision in revisions.items():
        lines = text.splitlines(keepends=True)
        matches = [index for index, line in enumerate(lines) if f'name="{name}"' in line]
        if len(matches) != 1:
            raise PinError(f"expected one XML project line for {name}, found {len(matches)}")
        index = matches[0]
        lines[index], count = re.subn(
            r'revision="[0-9a-f]{40}"', f'revision="{revision}"', lines[index]
        )
        if count != 1:
            raise PinError(f"could not replace XML revision for {name}")
        text = "".join(lines)
    MANIFEST_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-remote",
        action="store_true",
        help="compare committed pins with current maintained branch heads",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="write current branch heads after checking the upstream project set",
    )
    args = parser.parse_args()

    pins = load_pins()
    validate_local(pins)
    if not args.check_remote and not args.refresh:
        print("RiffBoot upstream pins and local manifest agree")
        return 0

    source, revisions = remote_snapshot(pins)
    changed = []
    if source != pins["raspberry_vanilla"]["source_manifest_revision"]:
        changed.append("raspberry-vanilla/android_local_manifest")
    old_revisions = {
        project["name"]: project["revision"]
        for project in pins["raspberry_vanilla"]["projects"]
    }
    changed.extend(
        name for name, revision in revisions.items() if old_revisions[name] != revision
    )
    if not changed:
        print("RiffBoot pins match current Raspberry Vanilla branch heads")
        return 0
    if not args.refresh:
        print("Upstream updates are available:")
        for name in changed:
            print(f"  {name}")
        print("Review upstream changes, then run with --refresh and re-run all gates.")
        return 2

    pins["captured_at"] = dt.date.today().isoformat()
    pins["raspberry_vanilla"]["source_manifest_revision"] = source
    for project in pins["raspberry_vanilla"]["projects"]:
        project["revision"] = revisions[project["name"]]
    replace_xml_revisions(revisions)
    PINS_PATH.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    validate_local(load_pins())
    print("Updated Raspberry Vanilla pins. Review the diff and re-run build/hardware gates.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PinError as error:
        print(f"riffboot: error: {error}", file=sys.stderr)
        raise SystemExit(1)
