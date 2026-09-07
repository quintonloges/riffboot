#!/usr/bin/env python3
"""Create the fixed CMA-placement diagnostic image from its verified parent."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import BinaryIO


ROOT = pathlib.Path(__file__).resolve().parents[1]
PARENT_SHA256 = "b8158f8411286dbaf9979c76cbddada383634ac47a8fecac4854873fe1ab4afc"
PARENT_SIZE = 15_360_000_000
PARENT_BUILD_INFO = ROOT / "out/riffboot-diagnostics-rpi5-0.1.0-dev.build-info.txt"
PARENT_BUILD_INFO_SHA256 = "d1dfabf73ea768ae32d1e1fcb40b36ef152b79454f2777555535b6e19f286e0b"
PARENT_SOURCE_MANIFEST = ROOT / "out/riffboot-diagnostics-rpi5-0.1.0-dev.source-manifest.xml"
PARENT_SOURCE_MANIFEST_SHA256 = "488584801379ecdeb74838b8bb99b568f301236f2294c01580193e9938b8bd2d"
ARTIFACT_STEM = "riffboot-diagnostics-cma320-rpi5-0.1.0-dev"
EXPERIMENT_ARGUMENT = "cma=320M@0-1G"
PRISTINE_CMDLINE = (
    b"console=ttyAMA10,115200 androidboot.hardware=rpi5 "
    b"androidboot.verifiedbootstate=orange androidboot.selinux=permissive\n"
)
EXPECTED_BOOT_PAYLOADS = 386
CHUNK_SIZE = 4 * 1024 * 1024
VERSION_LINE_LIMIT = 512


def load_layout_validator():
    path = ROOT / "scripts/check-image.py"
    spec = importlib.util.spec_from_file_location("riffboot_check_image_cma", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load image layout validator: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK_IMAGE = load_layout_validator()


class ExperimentError(RuntimeError):
    pass


@dataclass(frozen=True)
class RegionEvidence:
    offset: int
    size: int
    parent_sha256: str
    output_sha256: str


def sha256_file(path: pathlib.Path, block_size: int = CHUNK_SIZE) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(block_size):
            digest.update(chunk)
    return digest.hexdigest()


def progress(message: str) -> None:
    print(f"riffboot: {message}", file=sys.stderr, flush=True)


def tool_version(command: list[str], label: str) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ExperimentError(f"could not identify {label} version: {error}") from error
    if result.returncode:
        message = result.stderr.strip() or result.stdout.strip()
        raise ExperimentError(f"could not identify {label} version: {message}")
    lines = [line.strip() for line in (result.stdout + "\n" + result.stderr).splitlines() if line.strip()]
    if not lines:
        raise ExperimentError(f"could not identify {label} version: empty output")
    return lines[0][:VERSION_LINE_LIMIT]


def lstat_regular(path: pathlib.Path, label: str) -> os.stat_result:
    try:
        metadata = path.lstat()
    except FileNotFoundError as error:
        raise ExperimentError(f"{label} does not exist: {path}") from error
    if stat.S_ISLNK(metadata.st_mode):
        raise ExperimentError(f"{label} must not be a symlink: {path}")
    if not stat.S_ISREG(metadata.st_mode):
        raise ExperimentError(f"{label} is not a regular file: {path}")
    return metadata


def validate_parent(path: pathlib.Path) -> tuple[os.stat_result, str]:
    metadata = lstat_regular(path, "baseline")
    if metadata.st_size != PARENT_SIZE:
        raise ExperimentError(
            f"baseline size is {metadata.st_size}, expected {PARENT_SIZE} bytes"
        )
    CHECK_IMAGE.validate(path)
    digest = sha256_file(path)
    if digest != PARENT_SHA256:
        raise ExperimentError(
            f"baseline SHA-256 is {digest}, expected fixed parent {PARENT_SHA256}"
        )
    return metadata, digest


def parse_build_info(data: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ExperimentError("parent build-info is not UTF-8") from error
    for line in text.splitlines():
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in result:
            raise ExperimentError(f"duplicate parent build-info key: {key}")
        result[key] = value
    return result


def validate_provenance() -> dict[str, object]:
    expected = (
        (PARENT_BUILD_INFO, PARENT_BUILD_INFO_SHA256, "parent build-info"),
        (PARENT_SOURCE_MANIFEST, PARENT_SOURCE_MANIFEST_SHA256, "parent source manifest"),
    )
    evidence: dict[str, object] = {}
    for path, expected_hash, label in expected:
        lstat_regular(path, label)
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            raise ExperimentError(
                f"{label} SHA-256 is {actual_hash}, expected {expected_hash}: {path}"
            )
        evidence[label.replace(" ", "_")] = {
            "path": str(path.resolve()),
            "sha256": actual_hash,
        }

    fields = parse_build_info(PARENT_BUILD_INFO.read_bytes())
    required_fields = {
        "raw_sha256": PARENT_SHA256,
        "resolved_manifest_sha256": PARENT_SOURCE_MANIFEST_SHA256,
        "product": "riffboot_rpi5_diagnostics",
        "variant": "userdebug",
        "boot_media": "sd",
    }
    for key, value in required_fields.items():
        if fields.get(key) != value:
            raise ExperimentError(
                f"parent build-info {key} is {fields.get(key)!r}, expected {value!r}"
            )
    evidence["identity"] = {
        key: fields[key]
        for key in (
            "riffboot_version",
            "riffboot_revision",
            "riffboot_dirty",
            "upstream_workspace_dirty",
            "development_override",
            "source_input_sha256",
            "resolved_manifest_sha256",
            "aosp_release",
            "aosp_manifest_revision",
            "raspberry_vanilla_manifest_revision",
            "product",
            "variant",
            "boot_media",
            "raw_sha256",
        )
    }
    return evidence


def output_paths(output_dir: pathlib.Path) -> dict[str, pathlib.Path]:
    raw = output_dir / f"{ARTIFACT_STEM}.img"
    compressed = output_dir / f"{ARTIFACT_STEM}.img.xz"
    return {
        "raw": raw,
        "compressed": compressed,
        "checksum": output_dir / f"{ARTIFACT_STEM}.img.xz.sha256",
        "experiment": output_dir / f"{ARTIFACT_STEM}.experiment.json",
    }


def path_lexists(path: pathlib.Path) -> bool:
    return os.path.lexists(os.fspath(path))


def refuse_existing_finals(paths: dict[str, pathlib.Path]) -> None:
    for path in paths.values():
        if path_lexists(path):
            raise ExperimentError(f"refusing to replace existing output: {path}")


def prepare_output_dir(path: pathlib.Path) -> None:
    if path_lexists(path):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ExperimentError(f"output directory must not be a symlink: {path}")
        if not stat.S_ISDIR(metadata.st_mode):
            raise ExperimentError(f"output path is not a directory: {path}")
    else:
        path.mkdir(parents=True)


def copy_parent(parent: pathlib.Path, output: pathlib.Path) -> None:
    command = ["cp", "--reflink=auto", "--sparse=always", "--", str(parent), str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ExperimentError(f"baseline copy failed: {result.stderr.strip()}")
    parent_metadata = parent.stat()
    output_metadata = lstat_regular(output, "staged raw image")
    if (parent_metadata.st_dev, parent_metadata.st_ino) == (
        output_metadata.st_dev,
        output_metadata.st_ino,
    ):
        raise ExperimentError("staged raw image aliases the baseline inode")
    output.chmod(output_metadata.st_mode | stat.S_IWUSR)
    try:
        with output.open("r+b"):
            pass
    except OSError as error:
        raise ExperimentError(f"staged raw image is not writable: {output}") from error


def boot_partition(path: pathlib.Path) -> tuple[int, int]:
    with path.open("rb") as stream:
        mbr = CHECK_IMAGE.read_sector(stream, 0)
        _, start_sector, sector_count = CHECK_IMAGE.partition_entry(mbr, 0)
    return start_sector * CHECK_IMAGE.SECTOR_SIZE, sector_count * CHECK_IMAGE.SECTOR_SIZE


def mtools_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment["MTOOLS_SKIP_CHECK"] = "1"
    return environment


def run_checked(command: list[str], label: str, **kwargs) -> None:
    try:
        result = subprocess.run(command, capture_output=True, text=True, **kwargs)
    except subprocess.TimeoutExpired as error:
        raise ExperimentError(f"{label} timed out") from error
    except OSError as error:
        raise ExperimentError(f"could not run {command[0]} for {label}: {error}") from error
    if result.returncode:
        message = result.stderr.strip() or result.stdout.strip()
        raise ExperimentError(f"{label} failed: {message}")


def extract_boot_payloads(
    raw: pathlib.Path, destination: pathlib.Path, boot_offset: int, mcopy: str
) -> None:
    destination.mkdir()
    run_checked(
        [mcopy, "-s", "-i", f"{raw}@@{boot_offset}", "::*", str(destination)],
        "boot payload extraction",
        env=mtools_environment(),
        timeout=180,
    )


def payload_hashes(root: pathlib.Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or (path.exists() and not (path.is_file() or path.is_dir())):
            raise ExperimentError(f"unexpected extracted boot payload type: {path}")
        if path.is_file():
            name = path.relative_to(root).as_posix()
            result[name] = sha256_file(path)
    return result


def append_experiment_argument(before: bytes) -> bytes:
    if before != PRISTINE_CMDLINE:
        raise ExperimentError("cmdline.txt does not match the fixed pristine diagnostic command line")
    if EXPERIMENT_ARGUMENT.encode("ascii") in before.split():
        raise ExperimentError(f"cmdline.txt already contains {EXPERIMENT_ARGUMENT}")
    return before[:-1] + b" " + EXPERIMENT_ARGUMENT.encode("ascii") + b"\n"


def replace_cmdline(
    raw: pathlib.Path,
    source: pathlib.Path,
    boot_offset: int,
    mcopy: str,
) -> None:
    run_checked(
        [mcopy, "-o", "-i", f"{raw}@@{boot_offset}", str(source), "::cmdline.txt"],
        "cmdline.txt replacement",
        env=mtools_environment(),
        timeout=60,
    )


def compare_payloads(
    before: dict[str, str],
    after: dict[str, str],
    expected_count: int = EXPECTED_BOOT_PAYLOADS,
) -> dict[str, object]:
    if len(before) != expected_count:
        raise ExperimentError(
            f"parent boot contains {len(before)} payload files, expected {expected_count}"
        )
    if set(before) != set(after):
        missing = sorted(set(before) - set(after))
        added = sorted(set(after) - set(before))
        raise ExperimentError(f"boot payload names changed: missing={missing}, added={added}")
    changed = sorted(name for name in before if before[name] != after[name])
    if changed != ["cmdline.txt"]:
        raise ExperimentError(f"unexpected changed boot payloads: {changed}")
    return {
        "payload_count": len(before),
        "unchanged_payload_count": len(before) - 1,
        "changed_payloads": changed,
    }


def read_exact(stream: BinaryIO, amount: int, label: str) -> bytes:
    data = stream.read(amount)
    if len(data) != amount:
        raise ExperimentError(f"short read while comparing {label}")
    return data


def compare_region(
    parent: pathlib.Path,
    output: pathlib.Path,
    offset: int,
    size: int,
    block_size: int = CHUNK_SIZE,
) -> RegionEvidence:
    parent_hash = hashlib.sha256()
    output_hash = hashlib.sha256()
    remaining = size
    compared = 0
    with parent.open("rb") as parent_stream, output.open("rb") as output_stream:
        parent_stream.seek(offset)
        output_stream.seek(offset)
        while remaining:
            amount = min(block_size, remaining)
            left = read_exact(parent_stream, amount, "parent region")
            right = read_exact(output_stream, amount, "output region")
            parent_hash.update(left)
            output_hash.update(right)
            if left != right:
                first = next(index for index, pair in enumerate(zip(left, right)) if pair[0] != pair[1])
                raise ExperimentError(
                    f"bytes outside boot partition differ at raw offset {offset + compared + first}"
                )
            compared += amount
            remaining -= amount
    return RegionEvidence(offset, size, parent_hash.hexdigest(), output_hash.hexdigest())


def compare_outside_boot(
    parent: pathlib.Path,
    output: pathlib.Path,
    boot_offset: int,
    boot_size: int,
    image_size: int,
    block_size: int = CHUNK_SIZE,
) -> list[RegionEvidence]:
    boot_end = boot_offset + boot_size
    if boot_offset < 0 or boot_size <= 0 or boot_end > image_size:
        raise ExperimentError("invalid boot partition bounds")
    return [
        compare_region(parent, output, 0, boot_offset, block_size),
        compare_region(parent, output, boot_end, image_size - boot_end, block_size),
    ]


def ensure_parent_unchanged(path: pathlib.Path, original: os.stat_result) -> None:
    current = path.lstat()
    identity_before = (original.st_dev, original.st_ino, original.st_size, original.st_mtime_ns)
    identity_after = (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
    if identity_after != identity_before or not stat.S_ISREG(current.st_mode):
        raise ExperimentError("baseline changed while constructing experiment")


def compress(raw: pathlib.Path, destination: pathlib.Path, jobs: int) -> None:
    try:
        with destination.open("xb") as output:
            result = subprocess.run(
                ["xz", f"-T{jobs}", "-6", "--stdout", "--", str(raw)],
                stdout=output,
                stderr=subprocess.PIPE,
            )
    except OSError as error:
        raise ExperimentError(f"could not compress diagnostic image: {error}") from error
    if result.returncode:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise ExperimentError(f"xz compression failed: {message}")


def publish_no_replace(staged: dict[str, pathlib.Path], finals: dict[str, pathlib.Path]) -> None:
    published: list[tuple[pathlib.Path, tuple[int, int]]] = []
    try:
        for key in ("raw", "compressed", "checksum", "experiment"):
            source = staged[key]
            destination = finals[key]
            source_stat = lstat_regular(source, f"staged {key}")
            try:
                os.link(source, destination, follow_symlinks=False)
            except FileExistsError as error:
                raise ExperimentError(f"output appeared during publication: {destination}") from error
            published.append((destination, (source_stat.st_dev, source_stat.st_ino)))
    except Exception:
        for path, expected_identity in reversed(published):
            try:
                current = path.lstat()
                if (current.st_dev, current.st_ino) == expected_identity:
                    path.unlink()
            except FileNotFoundError:
                pass
        raise


def make_experiment(parent: pathlib.Path, output_dir: pathlib.Path, jobs: int) -> dict[str, pathlib.Path]:
    if jobs < 1:
        raise ExperimentError("--jobs must be at least 1")
    for tool in ("cp", "mcopy", "xz"):
        if shutil.which(tool) is None:
            raise ExperimentError(f"required host tool not found: {tool}")

    prepare_output_dir(output_dir)
    finals = output_paths(output_dir)
    refuse_existing_finals(finals)
    host_tools = {
        "cp": tool_version(["cp", "--version"], "cp"),
        "mcopy": tool_version(["mcopy", "-V"], "mcopy"),
        "xz": tool_version(["xz", "--version"], "xz"),
    }
    progress("validating fixed parent image and provenance")
    provenance = validate_provenance()
    parent_metadata, parent_hash = validate_parent(parent)
    boot_offset, boot_size = boot_partition(parent)
    if boot_offset != 1_048_576:
        raise ExperimentError(f"boot partition offset is {boot_offset}, expected 1048576")

    staging = pathlib.Path(tempfile.mkdtemp(prefix=f".{ARTIFACT_STEM}.", dir=output_dir))
    staged = {key: staging / path.name for key, path in finals.items()}
    before_dir = staging / "boot-before"
    after_dir = staging / "boot-after"
    try:
        progress("copying parent image and changing only boot cmdline.txt")
        copy_parent(parent, staged["raw"])
        extract_boot_payloads(parent, before_dir, boot_offset, "mcopy")
        before_payloads = payload_hashes(before_dir)
        before_cmdline = (before_dir / "cmdline.txt").read_bytes()
        after_cmdline = append_experiment_argument(before_cmdline)
        replacement = staging / "cmdline.txt"
        replacement.write_bytes(after_cmdline)
        replace_cmdline(staged["raw"], replacement, boot_offset, "mcopy")

        progress("verifying layout, boot payloads, and unchanged regions")
        CHECK_IMAGE.validate(staged["raw"])
        extract_boot_payloads(staged["raw"], after_dir, boot_offset, "mcopy")
        after_payloads = payload_hashes(after_dir)
        payload_evidence = compare_payloads(before_payloads, after_payloads)
        if (after_dir / "cmdline.txt").read_bytes() != after_cmdline:
            raise ExperimentError("cmdline.txt read-back differs from requested experiment")

        outside = compare_outside_boot(
            parent, staged["raw"], boot_offset, boot_size, PARENT_SIZE
        )
        output_hash = sha256_file(staged["raw"])
        if output_hash == parent_hash:
            raise ExperimentError("experiment raw image has the parent SHA-256; mutation is absent")
        ensure_parent_unchanged(parent, parent_metadata)

        progress("compressing verified CMA diagnostic image")
        compress(staged["raw"], staged["compressed"], jobs)
        compressed_hash = sha256_file(staged["compressed"])
        staged["checksum"].write_text(
            f"{compressed_hash}  {finals['compressed'].name}\n", encoding="utf-8"
        )
        report = {
            "schema_version": 1,
            "experiment": "rpi5-cma320-below-1g",
            "hardware_tested": False,
            "parent": {
                "provided_path": str(parent),
                "resolved_path": str(parent.resolve()),
                "size_bytes": PARENT_SIZE,
                "sha256": parent_hash,
                "provenance": provenance,
            },
            "recipe": {
                "constructor": {
                    "path": "scripts/make-cma-diagnostic.py",
                    "sha256": sha256_file(pathlib.Path(__file__).resolve()),
                },
                "copy": ["cp", "--reflink=auto", "--sparse=always"],
                "partition": "boot (MBR partition 1)",
                "boot_offset_bytes": boot_offset,
                "boot_size_bytes": boot_size,
                "changed_file": "cmdline.txt",
                "append_argument": EXPERIMENT_ARGUMENT,
                "mtools_image_offset_bytes": boot_offset,
                "compression": {"tool": "xz", "level": 6, "jobs": jobs},
                "layout_validator": {
                    "path": "scripts/check-image.py",
                    "sha256": sha256_file(ROOT / "scripts/check-image.py"),
                },
                "host_tool_versions": host_tools,
            },
            "delta": {
                "cmdline_before": before_cmdline.decode("ascii"),
                "cmdline_after": after_cmdline.decode("ascii"),
                "cmdline_before_sha256": before_payloads["cmdline.txt"],
                "cmdline_after_sha256": after_payloads["cmdline.txt"],
                **payload_evidence,
            },
            "verification": {
                "layout_validator": "scripts/check-image.py",
                "layout_valid": True,
                "outside_boot_regions": [item.__dict__ for item in outside],
                "outside_boot_bytes_identical": True,
                "raw_size_bytes": staged["raw"].stat().st_size,
                "raw_sha256": output_hash,
                "compressed_size_bytes": staged["compressed"].stat().st_size,
                "compressed_sha256": compressed_hash,
            },
            "outputs": {key: path.name for key, path in finals.items()},
        }
        staged["experiment"].write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )

        refuse_existing_finals(finals)
        progress("publishing verified outputs without replacement")
        publish_no_replace(staged, finals)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return finals


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=pathlib.Path)
    parser.add_argument("--output-dir", type=pathlib.Path, default=ROOT / "out")
    parser.add_argument("--jobs", type=int, default=4, help="xz compression threads (default: 4)")
    args = parser.parse_args()

    try:
        outputs = make_experiment(args.baseline, args.output_dir, args.jobs)
    except (CHECK_IMAGE.ImageError, ExperimentError, OSError) as error:
        print(f"riffboot: error: CMA diagnostic creation failed: {error}", file=sys.stderr)
        return 1

    for key in ("raw", "compressed", "checksum", "experiment"):
        print(f"{key}={outputs[key]}")
    print("This CMA variant has not been tested on Raspberry Pi hardware.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
