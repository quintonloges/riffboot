#!/usr/bin/env python3
"""Verify the pinned Pi 5 controller-support chain without mounting images."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any, Mapping


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE = REPO_ROOT / ".work" / "aosp"
KERNEL_LOCK_PATH = REPO_ROOT / "manifest" / "kernel.json"
PINS_PATH = REPO_ROOT / "manifest" / "pins.json"

ARM64_MAGIC_OFFSET = 56
ARM64_MAGIC = 0x644D5241
IKCFG_START = b"IKCFG_ST"
IKCFG_END = b"IKCFG_ED"
MAX_KERNEL_IMAGE_SIZE = 256 * 1024 * 1024
MAX_CONFIG_COMPRESSED_SIZE = 2 * 1024 * 1024
MAX_CONFIG_SIZE = 1024 * 1024
MAX_SOURCE_FILE_SIZE = 16 * 1024 * 1024
MAX_CMDLINE_SIZE = 64 * 1024

REQUIRED_CONFIG = (
    "CONFIG_JOYSTICK_XPAD",
    "CONFIG_INPUT",
    "CONFIG_INPUT_JOYSTICK",
    "CONFIG_INPUT_EVDEV",
    "CONFIG_INPUT_KEYBOARD",
    "CONFIG_KEYBOARD_GPIO",
    "CONFIG_HID",
    "CONFIG_HID_GENERIC",
    "CONFIG_USB_HID",
    "CONFIG_USB",
    "CONFIG_USB_XHCI_HCD",
    "CONFIG_USB_XHCI_PCI",
    "CONFIG_USB_XHCI_PLATFORM",
)

CRKD_DEVICES = (
    (0x0351, 0x1000, "CRKD LP Blueberry Burst Pro Edition (Xbox)"),
    (0x0351, 0x2000, "CRKD LP Black Tribal Edition (Xbox) "),
    (0x3651, 0x1000, "CRKD SG"),
)
# The user's PC / mode 8 report identifies as this existing XInput guitar.
XPLORER_DEVICE = (0x1430, 0x4748, "RedOctane Guitar Hero X-plorer")
XPAD_DEVICES = CRKD_DEVICES + (XPLORER_DEVICE,)
USB_ID_FORMAT = "<HHHHHBBBBBBB7xQ"
USB_ID_FLAGS = 0x0381
USB_ID_VENDORS = (0x0351, 0x3651, 0x045E, 0x1430)
USB_ID_PROTOCOLS = (1, 129)

EXPECTED_KEYS = {
    304: "BUTTON_A",
    305: "BUTTON_B",
    307: "BUTTON_X",
    308: "BUTTON_Y",
    310: "BUTTON_L1",
    311: "BUTTON_R1",
    314: "BUTTON_SELECT",
    315: "BUTTON_START",
    316: "BUTTON_MODE",
    317: "BUTTON_THUMBL",
    318: "BUTTON_THUMBR",
}
EXPECTED_AXES = {
    0x00: "X",
    0x01: "Y",
    0x02: "Z",
    0x03: "RX",
    0x04: "RY",
    0x05: "RZ",
    0x10: "HAT_X",
    0x11: "HAT_Y",
}
XPLORER_AXES = {**EXPECTED_AXES, 0x02: "LTRIGGER", 0x03: "Z", 0x04: "RZ", 0x05: "RTRIGGER"}
XPLORER_KEYLAYOUT = "frameworks/base/data/keyboards/Vendor_1430_Product_4748.kl"
REQUIRED_CMA_ARGUMENT = "cma=320M@0-1G"
EXPECTED_PREBUILT_PROJECT = "device/brcm/rpi5-kernel"
EXPECTED_BUILD_TARGET = "//common:rpi5"
EXPECTED_DEFCONFIG = "arch/arm64/configs/android_rpi5_defconfig"
EXPECTED_SOURCE_PATHS = {
    "drivers/input/joystick/xpad.c",
    EXPECTED_DEFCONFIG,
    "BUILD.bazel",
}


class VerificationError(RuntimeError):
    """A controller-support evidence check failed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise VerificationError(f"{label} is missing: {path}") from error
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"could not read {label} {path}: {error}") from error
    if not isinstance(value, dict):
        raise VerificationError(f"{label} must contain a JSON object: {path}")
    return value


def _required_string(mapping: Mapping[str, Any], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        raise VerificationError(f"{label} must contain a non-empty {key!r} string")
    return value


def _safe_relative_path(value: str, label: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise VerificationError(f"{label} is not a safe relative path: {value!r}")
    return path


def _validate_hex(value: str, length: int, label: str) -> None:
    if not re.fullmatch(rf"[0-9a-f]{{{length}}}", value):
        raise VerificationError(
            f"{label} must be a lowercase {length}-character hexadecimal value"
        )


def validate_lock_against_pins(
    kernel_lock: Mapping[str, Any], pins: Mapping[str, Any]
) -> None:
    if kernel_lock.get("schema_version") != 1:
        raise VerificationError("manifest/kernel.json has an unsupported schema_version")
    project_path = _required_string(kernel_lock, "prebuilt_project", "kernel lock")
    expected_revision = _required_string(
        kernel_lock, "prebuilt_revision", "kernel lock"
    )
    _safe_relative_path(project_path, "prebuilt_project")
    if project_path != EXPECTED_PREBUILT_PROJECT:
        raise VerificationError(
            f"kernel prebuilt_project is {project_path!r}; expected {EXPECTED_PREBUILT_PROJECT!r}"
        )
    _validate_hex(expected_revision, 40, "kernel prebuilt_revision")
    image_sha256 = _required_string(kernel_lock, "image_sha256", "kernel lock")
    _validate_hex(image_sha256, 64, "kernel image_sha256")
    source_revision = _required_string(kernel_lock, "source_revision", "kernel lock")
    _validate_hex(source_revision, 40, "kernel source_revision")
    build_target = _required_string(kernel_lock, "build_target", "kernel lock")
    if build_target != EXPECTED_BUILD_TARGET:
        raise VerificationError(
            f"kernel build_target is {build_target!r}; expected {EXPECTED_BUILD_TARGET!r}"
        )
    defconfig = _required_string(kernel_lock, "defconfig", "kernel lock")
    if defconfig != EXPECTED_DEFCONFIG:
        raise VerificationError(
            f"kernel defconfig is {defconfig!r}; expected {EXPECTED_DEFCONFIG!r}"
        )
    source_files = kernel_lock.get("source_files")
    if not isinstance(source_files, dict) or set(source_files) != EXPECTED_SOURCE_PATHS:
        raise VerificationError(
            "kernel source_files must contain exactly the xpad source, Pi 5 defconfig, "
            "and BUILD.bazel"
        )
    for relative, expected_hash in source_files.items():
        if not isinstance(relative, str) or not isinstance(expected_hash, str):
            raise VerificationError(
                "kernel source_files entries must map paths to SHA-256 strings"
            )
        _safe_relative_path(relative, "kernel source file")
        _validate_hex(expected_hash, 64, f"kernel source_files[{relative!r}]")

    raspberry_vanilla = pins.get("raspberry_vanilla")
    projects = raspberry_vanilla.get("projects") if isinstance(raspberry_vanilla, dict) else None
    if not isinstance(projects, list):
        raise VerificationError("manifest/pins.json has no raspberry_vanilla projects list")
    matches = [
        item
        for item in projects
        if isinstance(item, dict) and item.get("path") == project_path
    ]
    if len(matches) != 1:
        raise VerificationError(
            f"pins must contain exactly one project for {project_path!r}; found {len(matches)}"
        )
    pinned_revision = matches[0].get("revision")
    if pinned_revision != expected_revision:
        raise VerificationError(
            f"kernel prebuilt revision {expected_revision!r} does not match pins "
            f"revision {pinned_revision!r}"
        )


def _read_bounded(path: Path, maximum: int, label: str) -> bytes:
    try:
        size = path.stat().st_size
    except OSError as error:
        raise VerificationError(f"could not inspect {label} {path}: {error}") from error
    if not path.is_file():
        raise VerificationError(f"{label} is not a file: {path}")
    if size > maximum:
        raise VerificationError(f"{label} is too large ({size} bytes; limit {maximum})")
    try:
        return path.read_bytes()
    except OSError as error:
        raise VerificationError(f"could not read {label} {path}: {error}") from error


def extract_embedded_config(image: bytes) -> bytes:
    """Return an IKCONFIG gzip payload with bounded decompression."""
    if image.count(IKCFG_START) != 1:
        raise VerificationError("kernel Image must contain exactly one IKCFG_ST marker")
    start = image.index(IKCFG_START) + len(IKCFG_START)
    compressed_window = image[start : start + MAX_CONFIG_COMPRESSED_SIZE]
    if not compressed_window.startswith(b"\x1f\x8b\x08"):
        raise VerificationError("IKCFG_ST is not followed by a gzip configuration")

    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        config = decompressor.decompress(compressed_window, MAX_CONFIG_SIZE + 1)
    except zlib.error as error:
        raise VerificationError(f"embedded kernel configuration is invalid: {error}") from error
    if len(config) > MAX_CONFIG_SIZE or decompressor.unconsumed_tail:
        raise VerificationError(
            f"embedded kernel configuration exceeds {MAX_CONFIG_SIZE} bytes"
        )
    if not decompressor.eof:
        raise VerificationError(
            "embedded kernel configuration did not end within the compressed-size limit"
        )
    if not decompressor.unused_data.startswith(IKCFG_END):
        raise VerificationError("gzip configuration is not immediately followed by IKCFG_ED")
    marker_offset = start + len(compressed_window) - len(decompressor.unused_data)
    if image[marker_offset : marker_offset + len(IKCFG_END)] != IKCFG_END:
        raise VerificationError("embedded kernel configuration has an invalid IKCFG_ED boundary")
    if image.count(IKCFG_END) != 1:
        raise VerificationError("kernel Image must contain exactly one IKCFG_ED marker")
    return config


def parse_kernel_config(config: bytes) -> dict[str, str]:
    try:
        text = config.decode("utf-8")
    except UnicodeDecodeError as error:
        raise VerificationError("embedded kernel configuration is not UTF-8 text") from error
    values: dict[str, str] = {}
    duplicates: set[str] = set()
    for line in text.splitlines():
        match = re.fullmatch(r"(CONFIG_[A-Z0-9_]+)=(.*)", line)
        if match:
            if match.group(1) in values:
                duplicates.add(match.group(1))
            values[match.group(1)] = match.group(2)
    duplicate_required = sorted(duplicates.intersection(REQUIRED_CONFIG))
    if duplicate_required:
        raise VerificationError(
            "embedded kernel configuration repeats required options: "
            + ", ".join(duplicate_required)
        )
    for option in REQUIRED_CONFIG:
        value = values.get(option)
        if value != "y":
            shown = "missing" if value is None else value
            raise VerificationError(f"{option} is {shown}; expected built-in value y")
    return values


def _usb_id_record(vendor: int, protocol: int) -> bytes:
    if struct.calcsize(USB_ID_FORMAT) != 32:
        raise VerificationError("internal usb_device_id ARM64 layout is not 32 bytes")
    return struct.pack(
        USB_ID_FORMAT,
        USB_ID_FLAGS,
        vendor,
        0,
        0,
        0,
        0,
        0,
        0,
        255,
        93,
        protocol,
        0,
        0,
    )


def _all_offsets(data: bytes, pattern: bytes) -> list[int]:
    offsets: list[int] = []
    start = 0
    while True:
        offset = data.find(pattern, start)
        if offset < 0:
            return offsets
        offsets.append(offset)
        start = offset + 1


def verify_kernel_image_bytes(
    image: bytes, expected_sha256: str, expected_version: str
) -> dict[str, Any]:
    actual_sha256 = sha256_bytes(image)
    if actual_sha256 != expected_sha256:
        raise VerificationError(
            f"kernel Image SHA-256 is {actual_sha256}; expected {expected_sha256}"
        )
    if len(image) < ARM64_MAGIC_OFFSET + 4:
        raise VerificationError("kernel Image is too short to contain the ARM64 header")
    magic = struct.unpack_from("<I", image, ARM64_MAGIC_OFFSET)[0]
    if magic != ARM64_MAGIC:
        raise VerificationError(
            f"kernel Image ARM64 magic at byte 56 is {magic:#010x}; expected {ARM64_MAGIC:#010x}"
        )

    version_prefix = f"Linux version {expected_version} ".encode("ascii")
    version_offset = image.find(version_prefix)
    if version_offset < 0:
        raise VerificationError(
            f"kernel banner for locked version {expected_version!r} was not found"
        )
    banner_end = image.find(b"\0", version_offset, version_offset + 512)
    if banner_end < 0:
        raise VerificationError("kernel version banner is not NUL-terminated within 512 bytes")
    banner = image[version_offset:banner_end].decode("ascii", errors="replace")

    config = extract_embedded_config(image)
    parse_kernel_config(config)

    name_offsets: dict[str, int] = {}
    for _, _, name in XPAD_DEVICES:
        encoded = name.encode("ascii")
        offsets = _all_offsets(image, encoded + b"\0")
        if len(offsets) != 1:
            raise VerificationError(
                f"kernel Image must contain exactly one xpad device name {name!r}; "
                f"found {len(offsets)}"
            )
        name_offsets[name] = offsets[0]

    usb_offsets: dict[str, int] = {}
    for vendor in USB_ID_VENDORS:
        for protocol in USB_ID_PROTOCOLS:
            label = f"{vendor:04x}:protocol-{protocol}"
            offsets = _all_offsets(image, _usb_id_record(vendor, protocol))
            if len(offsets) != 1:
                raise VerificationError(
                    f"kernel Image must contain exactly one xpad USB interface ID "
                    f"for vendor 0x{vendor:04x}, protocol {protocol}; found {len(offsets)}"
                )
            usb_offsets[label] = offsets[0]
    return {
        "sha256": actual_sha256,
        "arm64_magic": True,
        "kernel_banner": banner,
        "embedded_config_sha256": sha256_bytes(config),
        "xpad_built_in": True,
        "crkd_device_name_offsets": {name: name_offsets[name] for _, _, name in CRKD_DEVICES},
        "xplorer_device_name_offset": name_offsets[XPLORER_DEVICE[2]],
        "xpad_usb_interface_offsets": usb_offsets,
    }


def verify_kernel_image(
    path: Path, expected_sha256: str, expected_version: str
) -> dict[str, Any]:
    image = _read_bounded(path, MAX_KERNEL_IMAGE_SIZE, "kernel Image")
    result = verify_kernel_image_bytes(image, expected_sha256, expected_version)
    result["path"] = str(path)
    return result


def parse_generic_keylayout(text: str, label: str = "Generic.kl") -> tuple[dict[int, str], dict[int, str]]:
    keys: dict[int, str] = {}
    axes: dict[int, str] = {}
    duplicate_keys: set[int] = set()
    duplicate_axes: set[int] = set()
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        key_match = re.fullmatch(r"key\s+(\d+)\s+(\S+)(?:\s+.*)?", line)
        if key_match:
            code = int(key_match.group(1), 10)
            if code in keys:
                duplicate_keys.add(code)
            keys[code] = key_match.group(2)
            continue
        axis_match = re.fullmatch(r"axis\s+(0x[0-9a-fA-F]+|\d+)\s+(\S+)(?:\s+.*)?", line)
        if axis_match:
            code = int(axis_match.group(1), 0)
            if code in axes:
                duplicate_axes.add(code)
            axes[code] = axis_match.group(2)
    required_duplicate_keys = sorted(duplicate_keys.intersection(EXPECTED_KEYS))
    required_duplicate_axes = sorted(duplicate_axes.intersection(EXPECTED_AXES))
    if required_duplicate_keys or required_duplicate_axes:
        details = []
        if required_duplicate_keys:
            details.append("keys " + ", ".join(map(str, required_duplicate_keys)))
        if required_duplicate_axes:
            details.append("axes " + ", ".join(hex(x) for x in required_duplicate_axes))
        raise VerificationError(f"{label} repeats required mappings: " + "; ".join(details))
    return keys, axes


def verify_generic_keylayout(path: Path) -> dict[str, Any]:
    data = _read_bounded(path, MAX_SOURCE_FILE_SIZE, "Pi vendor Generic.kl")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise VerificationError(f"Pi vendor Generic.kl is not UTF-8: {path}") from error
    keys, axes = parse_generic_keylayout(text)
    for code, expected in EXPECTED_KEYS.items():
        if keys.get(code) != expected:
            raise VerificationError(
                f"Generic.kl key {code} maps to {keys.get(code)!r}; expected {expected}"
            )
    for code, expected in EXPECTED_AXES.items():
        if axes.get(code) != expected:
            raise VerificationError(
                f"Generic.kl axis {code:#04x} maps to {axes.get(code)!r}; expected {expected}"
            )

    keylayout_dir = path.parent
    overrides = sorted(
        candidate.name
        for pattern in ("Vendor_0351_Product_*.kl", "Vendor_3651_Product_*.kl")
        for candidate in keylayout_dir.glob(pattern)
    )
    if overrides:
        raise VerificationError(
            "unexpected Pi vendor CRKD-specific keylayout files: " + ", ".join(overrides)
        )
    return {
        "path": str(path),
        "sha256": sha256_bytes(data),
        "keys_verified": {str(code): value for code, value in EXPECTED_KEYS.items()},
        "axes_verified": {f"0x{code:02x}": value for code, value in EXPECTED_AXES.items()},
        "crkd_specific_keylayouts": [],
    }


def verify_xplorer_keylayout(path: Path) -> dict[str, Any]:
    data = _read_bounded(path, MAX_SOURCE_FILE_SIZE, "X-plorer keylayout")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise VerificationError(f"X-plorer keylayout is not UTF-8: {path}") from error
    keys, axes = parse_generic_keylayout(text, "X-plorer keylayout")
    for code, expected in EXPECTED_KEYS.items():
        if keys.get(code) != expected:
            raise VerificationError(f"X-plorer key {code} maps to {keys.get(code)!r}; expected {expected}")
    for code, expected in XPLORER_AXES.items():
        if axes.get(code) != expected:
            raise VerificationError(f"X-plorer axis {code:#04x} maps to {axes.get(code)!r}; expected {expected}")
    return {
        "path": str(path), "sha256": sha256_bytes(data),
        "device": "1430:4748",
        "keys_verified": {str(code): value for code, value in EXPECTED_KEYS.items()},
        "axes_verified": {f"0x{code:02x}": value for code, value in XPLORER_AXES.items()},
    }


def _verify_xpad_source(text: str) -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    for vendor, product, name in XPAD_DEVICES:
        pattern = re.compile(
            rf'^\s*\{{\s*0x{vendor:04x}\s*,\s*0x{product:04x}\s*,\s*'
            rf'"{re.escape(name)}"\s*,\s*0\s*,\s*XTYPE_XBOX360\s*\}},\s*$',
            re.MULTILINE | re.IGNORECASE,
        )
        matches = pattern.findall(text)
        if len(matches) != 1:
            raise VerificationError(
                f"xpad.c must contain exactly one mapping-0 XTYPE_XBOX360 entry for "
                f"0x{vendor:04x}:0x{product:04x} {name!r}; found {len(matches)}"
            )
        devices.append(
            {"vendor": f"0x{vendor:04x}", "product": f"0x{product:04x}", "name": name}
        )
    for vendor in (0x0351, 0x3651, 0x1430):
        pattern = re.compile(
            rf"^\s*XPAD_XBOX360_VENDOR\(\s*0x{vendor:04x}\s*\)\s*,",
            re.MULTILINE | re.IGNORECASE,
        )
        matches = pattern.findall(text)
        if len(matches) != 1:
            raise VerificationError(
                f"xpad.c must contain exactly one XPAD_XBOX360_VENDOR(0x{vendor:04x}) "
                f"table entry; found {len(matches)}"
            )
    return devices


def _verify_build_route(text: str, expected_defconfig: str) -> None:
    blocks = re.findall(r"kernel_build\(\s*(.*?)^\)", text, re.MULTILINE | re.DOTALL)
    rpi5_blocks = [
        block for block in blocks if re.search(r'^\s*name\s*=\s*"rpi5"\s*,', block, re.MULTILINE)
    ]
    if len(rpi5_blocks) != 1:
        raise VerificationError(
            f"BUILD.bazel must contain exactly one kernel_build named rpi5; found {len(rpi5_blocks)}"
        )
    route = re.search(
        r'^\s*defconfig\s*=\s*"([^"]+)"\s*,', rpi5_blocks[0], re.MULTILINE
    )
    actual = route.group(1) if route else None
    if actual != expected_defconfig:
        raise VerificationError(
            f"//common:rpi5 uses defconfig {actual!r}; expected {expected_defconfig!r}"
        )
    goals_match = re.search(
        r"^\s*make_goals\s*=\s*\[(.*?)\]\s*,",
        rpi5_blocks[0],
        re.MULTILINE | re.DOTALL,
    )
    goals = set(re.findall(r'"([^"]+)"', goals_match.group(1))) if goals_match else set()
    required_goals = {"Image", "modules", "dtbs"}
    if not required_goals.issubset(goals):
        missing = ", ".join(sorted(required_goals - goals))
        raise VerificationError(f"//common:rpi5 make_goals is missing: {missing}")


def verify_source_tree(
    source_dir: Path, kernel_lock: Mapping[str, Any], embedded_config: bytes
) -> dict[str, Any]:
    source_files = kernel_lock.get("source_files")
    if not isinstance(source_files, dict) or not source_files:
        raise VerificationError("kernel lock has no source_files object")
    verified_files: dict[str, str] = {}
    contents: dict[str, bytes] = {}
    for relative, expected_hash in source_files.items():
        if not isinstance(relative, str) or not isinstance(expected_hash, str):
            raise VerificationError("kernel source_files entries must map paths to SHA-256 strings")
        relative_path = _safe_relative_path(relative, "kernel source file")
        path = source_dir / relative_path
        data = _read_bounded(path, MAX_SOURCE_FILE_SIZE, "kernel source file")
        actual_hash = sha256_bytes(data)
        if actual_hash != expected_hash:
            raise VerificationError(
                f"kernel source file {relative} SHA-256 is {actual_hash}; expected {expected_hash}"
            )
        verified_files[relative] = actual_hash
        contents[relative] = data

    defconfig_path = _required_string(kernel_lock, "defconfig", "kernel lock")
    if defconfig_path not in contents:
        raise VerificationError(f"locked defconfig {defconfig_path!r} is absent from source_files")
    if contents[defconfig_path] != embedded_config:
        raise VerificationError(
            f"source defconfig {defconfig_path} does not exactly match the Image's embedded config"
        )

    xpad_path = "drivers/input/joystick/xpad.c"
    build_path = "BUILD.bazel"
    for required_path in (xpad_path, build_path):
        if required_path not in contents:
            raise VerificationError(
                f"required source path {required_path!r} is absent from source_files"
            )
    try:
        xpad_text = contents[xpad_path].decode("utf-8")
        build_text = contents[build_path].decode("utf-8")
    except UnicodeDecodeError as error:
        raise VerificationError("locked kernel source evidence is not UTF-8 text") from error
    devices = _verify_xpad_source(xpad_text)
    _verify_build_route(build_text, defconfig_path)

    return {
        "performed": True,
        "verified": True,
        "directory": str(source_dir),
        "revision": _required_string(kernel_lock, "source_revision", "kernel lock"),
        "files": verified_files,
        "crkd_devices": [device for device in devices if device["vendor"] != "0x1430"],
        "xplorer_device": next(device for device in devices if device["vendor"] == "0x1430"),
        "xpad_vendor_aliases": ["0x0351", "0x3651", "0x1430"],
        "build_target": _required_string(kernel_lock, "build_target", "kernel lock"),
        "defconfig": defconfig_path,
    }


def _mtools_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["MTOOLS_SKIP_CHECK"] = "1"
    return environment


def _mcopy_file(mcopy: str, fat_image: Path, member: str, destination: Path) -> None:
    try:
        result = subprocess.run(
            [mcopy, "-i", str(fat_image), f"::{member}", str(destination)],
            capture_output=True,
            text=True,
            env=_mtools_environment(),
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise VerificationError(f"could not extract ::{member} with mcopy: {error}") from error
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "no detail"
        raise VerificationError(
            f"mcopy could not extract ::{member} from FAT boot image {fat_image}: {detail}"
        )


def verify_boot_partition(
    boot_image: Path, expected_kernel_sha256: str, require_cma: bool, mcopy: str | None = None
) -> dict[str, Any]:
    if not boot_image.is_file():
        raise VerificationError(f"boot image is not a FAT partition file: {boot_image}")
    executable = mcopy or shutil.which("mcopy")
    if not executable:
        raise VerificationError("mcopy was not found; install mtools to inspect --boot-image")
    boot_partition_sha256 = sha256_file(boot_image)
    with tempfile.TemporaryDirectory(prefix="riffboot-controller-") as temporary:
        destination = Path(temporary)
        kernel_path = destination / "Image"
        cmdline_path = destination / "cmdline.txt"
        _mcopy_file(executable, boot_image, "Image", kernel_path)
        _mcopy_file(executable, boot_image, "cmdline.txt", cmdline_path)
        kernel_data = _read_bounded(kernel_path, MAX_KERNEL_IMAGE_SIZE, "boot Image")
        cmdline_data = _read_bounded(cmdline_path, MAX_CMDLINE_SIZE, "boot cmdline.txt")

    kernel_sha256 = sha256_bytes(kernel_data)
    if kernel_sha256 != expected_kernel_sha256:
        raise VerificationError(
            f"boot ::Image SHA-256 is {kernel_sha256}; checked prebuilt is {expected_kernel_sha256}"
        )
    try:
        cmdline = cmdline_data.decode("utf-8").strip()
    except UnicodeDecodeError as error:
        raise VerificationError("boot ::cmdline.txt is not UTF-8 text") from error
    arguments = cmdline.split()
    overrides = sorted(argument for argument in arguments if argument.startswith("xpad."))
    if overrides:
        raise VerificationError(
            "boot command line contains xpad behavioral overrides: " + ", ".join(overrides)
        )
    cma_arguments = [argument for argument in arguments if argument.startswith("cma=")]
    if require_cma and cma_arguments != [REQUIRED_CMA_ARGUMENT]:
        shown = ", ".join(cma_arguments) if cma_arguments else "none"
        raise VerificationError(
            f"boot command line CMA arguments are {shown}; expected exactly {REQUIRED_CMA_ARGUMENT}"
        )
    return {
        "performed": True,
        "verified": True,
        "fat_partition": str(boot_image),
        "boot_partition_sha256": boot_partition_sha256,
        "kernel_sha256": kernel_sha256,
        "cmdline": cmdline,
        "cma_required": require_cma,
        "cma_argument_present": REQUIRED_CMA_ARGUMENT in arguments,
        "xpad_overrides": [],
    }


def verify_controller_support(
    workspace: Path,
    *,
    boot_image: Path | None = None,
    require_cma: bool = False,
    source_dir: Path | None = None,
    kernel_lock: Mapping[str, Any] | None = None,
    pins: Mapping[str, Any] | None = None,
    mcopy: str | None = None,
) -> dict[str, Any]:
    if require_cma and boot_image is None:
        raise VerificationError("--require-cma requires --boot-image")
    lock = (
        dict(kernel_lock)
        if kernel_lock is not None
        else _load_json(KERNEL_LOCK_PATH, "kernel lock")
    )
    pin_data = dict(pins) if pins is not None else _load_json(PINS_PATH, "source pins")
    validate_lock_against_pins(lock, pin_data)

    project = _safe_relative_path(
        _required_string(lock, "prebuilt_project", "kernel lock"), "prebuilt_project"
    )
    expected_sha256 = _required_string(lock, "image_sha256", "kernel lock")
    expected_version = _required_string(lock, "version", "kernel lock")
    kernel_path = workspace / project / "Image"
    kernel_result = verify_kernel_image(kernel_path, expected_sha256, expected_version)
    embedded_config = extract_embedded_config(
        _read_bounded(kernel_path, MAX_KERNEL_IMAGE_SIZE, "kernel Image")
    )

    keylayout_path = workspace / "device" / "brcm" / "rpi5" / "keylayout" / "Generic.kl"
    keylayout_result = verify_generic_keylayout(keylayout_path)
    xplorer_keylayout = verify_xplorer_keylayout(workspace / XPLORER_KEYLAYOUT)
    source_result: dict[str, Any] = {
        "performed": False,
        "verified": False,
        "directory": None,
    }
    if source_dir is not None:
        source_result = verify_source_tree(source_dir, lock, embedded_config)

    boot_result: dict[str, Any] = {
        "performed": False,
        "verified": False,
        "fat_partition": None,
        "boot_partition_sha256": None,
        "kernel_sha256": None,
    }
    if boot_image is not None:
        boot_result = verify_boot_partition(
            boot_image, expected_sha256, require_cma, mcopy=mcopy
        )

    return {
        "valid": True,
        "version": expected_version,
        "prebuilt_project": str(project),
        "prebuilt_revision": _required_string(lock, "prebuilt_revision", "kernel lock"),
        "prebuilt_image_sha256": kernel_result["sha256"],
        "boot_kernel_sha256": boot_result["kernel_sha256"],
        "xpad_built_in": kernel_result["xpad_built_in"],
        "kernel": kernel_result,
        "android_keylayout": keylayout_result,
        "xplorer_android_keylayout": xplorer_keylayout,
        "source_verification": source_result,
        "boot_verification": boot_result,
        "hardware_validation": False,
    }


def _default_workspace() -> Path:
    configured = os.environ.get("RIFFBOOT_WORKSPACE")
    return Path(configured) if configured else DEFAULT_WORKSPACE


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace",
        type=Path,
        default=_default_workspace(),
        help="AOSP workspace (default: RIFFBOOT_WORKSPACE or repository .work/aosp)",
    )
    parser.add_argument(
        "--boot-image",
        type=Path,
        help="FAT boot-partition image containing ::Image and ::cmdline.txt (not a disk image)",
    )
    parser.add_argument(
        "--require-cma",
        action="store_true",
        help=f"require exactly {REQUIRED_CMA_ARGUMENT} in boot cmdline.txt",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        help="matching kernel source checkout or evidence subset rooted at source paths",
    )
    parser.add_argument("--json", action="store_true", help="emit machine-readable evidence")
    args = parser.parse_args(argv)

    try:
        result = verify_controller_support(
            args.workspace,
            boot_image=args.boot_image,
            require_cma=args.require_cma,
            source_dir=args.source_dir,
        )
    except (VerificationError, OSError) as error:
        if args.json:
            print(
                json.dumps(
                    {
                        "valid": False,
                        "errors": [str(error)],
                        "hardware_validation": False,
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(
                f"riffboot: error: controller support verification failed: {error}",
                file=sys.stderr,
            )
        return 1

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"PASS: pinned ARM64 kernel {result['version']} ({result['prebuilt_image_sha256']})")
        print("PASS: xpad and required generic USB/input support are built in")
        print("PASS: CRKD device names and wired/wireless USB IDs are present")
        print("PASS: PC / mode 8 X-plorer identity, USB IDs and Android keylayout are present")
        print("PASS: Pi vendor Generic.kl retains standard controller mappings")
        if result["source_verification"]["verified"]:
            print("PASS: locked kernel source files, xpad entries, and //common:rpi5 route match")
        else:
            print("INFO: source verification was not requested")
        if result["boot_verification"]["verified"]:
            print("PASS: FAT boot payload uses the checked prebuilt Image and safe command line")
        else:
            print("INFO: boot-partition verification was not requested")
        print("INFO: hardware validation remains required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
