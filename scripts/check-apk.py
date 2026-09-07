#!/usr/bin/env python3
"""Inspect a user-supplied APK without copying or modifying it."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


DEFAULT_PACKAGE = "com.srylain.CloneHero"
DEFAULT_ABI = "arm64-v8a"


@dataclass(frozen=True)
class ApkInfo:
    package: str | None
    version_code: str | None
    version_name: str | None
    min_sdk: int | None
    target_sdk: int | None
    native_abis: tuple[str, ...]


def _quoted_value(line: str, key: str) -> str | None:
    match = re.search(rf"(?:^|\s){re.escape(key)}='([^']*)'", line)
    return match.group(1) if match else None


def _sdk_value(line: str) -> int | None:
    match = re.search(r":'([0-9]+)'", line)
    return int(match.group(1)) if match else None


def parse_badging(output: str) -> ApkInfo:
    package = version_code = version_name = None
    min_sdk = target_sdk = None
    native_abis: tuple[str, ...] = ()
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.startswith("package:"):
            package = _quoted_value(line, "name")
            version_code = _quoted_value(line, "versionCode")
            version_name = _quoted_value(line, "versionName")
        elif line.startswith("sdkVersion:") or line.startswith("minSdkVersion:"):
            min_sdk = _sdk_value(line)
        elif line.startswith("targetSdkVersion:"):
            target_sdk = _sdk_value(line)
        elif line.startswith("native-code:"):
            native_abis = tuple(re.findall(r"'([^']+)'", line))
    return ApkInfo(package, version_code, version_name, min_sdk, target_sdk, native_abis)


def validate(
    info: ApkInfo,
    expected_package: str,
    required_abi: str,
    min_target_sdk: int | None = None,
) -> list[str]:
    errors: list[str] = []
    if info.package != expected_package:
        errors.append(f"package is {info.package!r}; expected {expected_package!r}")
    if info.target_sdk is None:
        errors.append("target SDK was not reported by aapt2")
    elif min_target_sdk is not None and info.target_sdk < min_target_sdk:
        errors.append(
            f"target SDK {info.target_sdk} is below required {min_target_sdk}"
        )
    if required_abi not in info.native_abis:
        shown = ", ".join(info.native_abis) if info.native_abis else "none reported"
        errors.append(f"required ABI {required_abi!r} is absent; APK ABIs: {shown}")
    return errors


def find_aapt2(explicit: str | None) -> str:
    if explicit:
        candidate = Path(explicit)
        if not candidate.is_file():
            raise RuntimeError(f"aapt2 does not exist: {candidate}")
        return str(candidate)
    found = shutil.which("aapt2")
    if not found:
        raise RuntimeError(
            "aapt2 was not found. Pass --aapt2 /path/to/Android/Sdk/build-tools/<version>/aapt2"
        )
    return found


def inspect(apk: Path, aapt2: str) -> ApkInfo:
    process = subprocess.run(
        [aapt2, "dump", "badging", str(apk)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if process.returncode:
        detail = process.stderr.strip() or process.stdout.strip() or "no detail"
        raise RuntimeError(f"aapt2 could not inspect the APK: {detail}")
    return parse_badging(process.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check a local Clone Hero APK's identity and Pi 5 ABI."
    )
    parser.add_argument("apk", type=Path, help="path to a user-obtained APK")
    parser.add_argument("--aapt2", help="aapt2 executable (otherwise searched in PATH)")
    parser.add_argument("--expected-package", default=DEFAULT_PACKAGE)
    parser.add_argument("--require-abi", default=DEFAULT_ABI)
    parser.add_argument("--min-target-sdk", type=int)
    parser.add_argument("--json", action="store_true", help="emit machine-readable output")
    args = parser.parse_args(argv)

    if not args.apk.is_file():
        parser.error(f"APK is not a file: {args.apk}")
    try:
        info = inspect(args.apk, find_aapt2(args.aapt2))
    except RuntimeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    errors = validate(
        info, args.expected_package, args.require_abi, args.min_target_sdk
    )
    if args.json:
        result = asdict(info)
        result["native_abis"] = list(info.native_abis)
        result["valid"] = not errors
        result["errors"] = errors
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"package:      {info.package or 'unknown'}")
        print(f"version code: {info.version_code or 'unknown'}")
        print(f"version name: {info.version_name or 'unknown'}")
        print(f"minimum SDK:  {info.min_sdk if info.min_sdk is not None else 'unknown'}")
        print(f"target SDK:   {info.target_sdk if info.target_sdk is not None else 'unknown'}")
        print(f"native ABIs:  {', '.join(info.native_abis) or 'none reported'}")
        if errors:
            for error in errors:
                print(f"FAIL: {error}", file=sys.stderr)
        else:
            print("PASS: APK identity and required ABI match")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
