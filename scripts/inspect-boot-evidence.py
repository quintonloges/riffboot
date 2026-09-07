#!/usr/bin/env python3
"""Inspect bounded offline Android boot evidence in a Raspberry Vanilla raw image."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import selectors
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]
SECTOR_SIZE = 512
PARTITIONS = {
    "userdata": (7_383_040 * SECTOR_SIZE, 22_616_960 * SECTOR_SIZE),
    "metadata": (7_348_224 * SECTOR_SIZE, 32_768 * SECTOR_SIZE),
}
BASELINE_COMPARE_PARTITIONS = {
    "system": (266_240 * SECTOR_SIZE, 6_291_456 * SECTOR_SIZE),
    "vendor": (6_559_744 * SECTOR_SIZE, 786_432 * SECTOR_SIZE),
}
PROBES = {
    "userdata": (
        # Prioritize the deliberate diagnostic capture over a tombstone storm.
        ("/misc/riffboot-diagnostics", True),
        ("/misc/bootstat", True),
        ("/system/dropbox", True),
        ("/misc/logd", True),
        ("/tombstones", True),
        ("/anr", True),
        ("/system", False),
    ),
    "metadata": (
        ("/ota", False),
        ("/apex", False),
        ("/staged-install", False),
        ("/vold", False),
        ("/", False),
    ),
}
MAX_COMMAND_OUTPUT = 256 * 1024
MAX_EXTRACT_BYTES = 1024 * 1024
MAX_TOTAL_EXTRACT_BYTES = 8 * 1024 * 1024
MAX_ENTRIES = 256
MAX_DIRECTORY_DEPTH = 2
COMMAND_TIMEOUT_SECONDS = 30
EXTRACTION_TIMEOUT_SECONDS = 300
SPACE_RESERVE_BYTES = 64 * 1024 * 1024
EXT4_MAGIC = 0xEF53
EXT4_FEATURE_INCOMPAT_64BIT = 0x0080


class InspectionError(RuntimeError):
    pass


def _load_check_image():
    path = ROOT / "scripts/check-image.py"
    spec = importlib.util.spec_from_file_location("riffboot_check_image", path)
    if spec is None or spec.loader is None:
        raise InspectionError("could not load scripts/check-image.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK_IMAGE = _load_check_image()


@dataclasses.dataclass(frozen=True)
class Ext4Layout:
    block_size: int
    blocks_count: int

    @property
    def filesystem_size(self) -> int:
        return self.block_size * self.blocks_count


@dataclasses.dataclass(frozen=True)
class CommandResult:
    stdout: bytes
    stderr: bytes
    returncode: int
    stdout_truncated: bool
    stderr_truncated: bool

    @property
    def truncated(self) -> bool:
        return self.stdout_truncated or self.stderr_truncated


def validate_regular_file(path: pathlib.Path, label: str) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as error:
        raise InspectionError(f"{label} cannot be inspected: {error.strerror or error}") from error
    if path.is_symlink() or not stat.S_ISREG(info.st_mode):
        raise InspectionError(f"{label} must be a regular, non-symlink file")
    return info


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _pread_exact(fd: int, length: int, offset: int, limit: int) -> bytes:
    if length < 0 or offset < 0 or offset + length > limit:
        raise InspectionError("ext4 metadata points outside its validated partition")
    data = os.pread(fd, length, offset)
    if len(data) != length:
        raise InspectionError("short read while inspecting ext4 metadata")
    return data


def read_ext4_layout(image_fd: int, partition_offset: int, partition_size: int) -> Ext4Layout:
    partition_end = partition_offset + partition_size
    superblock = _pread_exact(image_fd, 1024, partition_offset + 1024, partition_end)
    if _u16(superblock, 0x38) != EXT4_MAGIC:
        raise InspectionError("partition does not contain an ext4 superblock")

    block_size_exponent = _u32(superblock, 0x18)
    if block_size_exponent > 6:
        raise InspectionError("unsupported ext4 block size exponent")
    block_size = 1024 << block_size_exponent
    incompat = _u32(superblock, 0x60)
    blocks_count = _u32(superblock, 0x04)
    if incompat & EXT4_FEATURE_INCOMPAT_64BIT:
        blocks_count |= _u32(superblock, 0x150) << 32
    if not blocks_count:
        raise InspectionError("invalid zero-sized ext4 filesystem")
    filesystem_size = blocks_count * block_size
    if filesystem_size > partition_size:
        raise InspectionError("ext4 filesystem extends outside its validated partition")
    return Ext4Layout(block_size=block_size, blocks_count=blocks_count)


def make_sparse_partition(
    image: pathlib.Path,
    destination: pathlib.Path,
    partition_offset: int,
    partition_size: int,
    e2image: pathlib.Path,
) -> Ext4Layout:
    source_fd = os.open(image, os.O_RDONLY | os.O_CLOEXEC)
    try:
        layout = read_ext4_layout(source_fd, partition_offset, partition_size)
        free = shutil.disk_usage(destination.parent).free
        if free < partition_size + SPACE_RESERVE_BYTES:
            raise InspectionError(
                "insufficient temporary space: need at least "
                f"{partition_size + SPACE_RESERVE_BYTES} bytes free"
            )
        extraction = run_bounded(
            [
                str(e2image),
                "-ra",
                "-o",
                str(partition_offset),
                str(image),
                str(destination),
            ],
            timeout_seconds=EXTRACTION_TIMEOUT_SECONDS,
        )
        extraction_text = _text(extraction.stdout + extraction.stderr)
        if extraction.returncode != 0 or extraction.truncated:
            extraction_text = extraction_text.replace(str(image), "<image>")
            extraction_text = extraction_text.replace(str(destination), "<temporary>")
            raise InspectionError(f"e2image extraction failed: {extraction_text.strip()[:300]}")
        destination_info = validate_regular_file(destination, "temporary e2image output")
        if destination_info.st_size != layout.filesystem_size:
            raise InspectionError(
                "e2image output size does not match the bounded ext4 filesystem size"
            )
        return layout
    finally:
        os.close(source_fd)


def run_bounded(
    argv: list[str], limit: int = MAX_COMMAND_OUTPUT,
    *, timeout_seconds: float = COMMAND_TIMEOUT_SECONDS,
) -> CommandResult:
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if process.stdout is None or process.stderr is None:
        process.kill()
        process.wait()
        raise InspectionError("could not capture debugfs output")
    selector = selectors.DefaultSelector()
    chunks = {"stdout": bytearray(), "stderr": bytearray()}
    truncated_streams: set[str] = set()
    deadline = time.monotonic() + timeout_seconds
    try:
        selector.register(process.stdout, selectors.EVENT_READ, "stdout")
        selector.register(process.stderr, selectors.EVENT_READ, "stderr")
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                process.kill()
                process.wait()
                raise InspectionError("subprocess command timed out")
            events = selector.select(min(remaining, 0.25))
            for key, _ in events:
                data = os.read(key.fileobj.fileno(), 65536)
                if not data:
                    selector.unregister(key.fileobj)
                    continue
                target = chunks[key.data]
                available = max(0, limit - len(target))
                target.extend(data[:available])
                if len(data) > available:
                    truncated_streams.add(key.data)
                    process.kill()
        try:
            returncode = process.wait(timeout=max(0.01, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            raise InspectionError("subprocess command timed out") from error
        return CommandResult(
            bytes(chunks["stdout"]),
            bytes(chunks["stderr"]),
            returncode,
            "stdout" in truncated_streams,
            "stderr" in truncated_streams,
        )
    finally:
        selector.close()
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
        process.stderr.close()


def _debugfs(debugfs: pathlib.Path, filesystem: pathlib.Path, command: str, limit: int = MAX_COMMAND_OUTPUT) -> CommandResult:
    # Every command is generated internally. Paths found in an image are never interpolated.
    return run_bounded([str(debugfs), "-R", command, str(filesystem)], limit)


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="backslashreplace")


def _scrub_host_paths(text: str, replacements: dict[str, str]) -> str:
    for path, label in sorted(replacements.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(path, label)
    return text


def _parse_stats(text: str) -> dict[str, str]:
    wanted = {
        "Filesystem UUID",
        "Filesystem state",
        "Filesystem created",
        "Last mount time",
        "Last write time",
        "Mount count",
        "Maximum mount count",
        "Last checked",
        "Lifetime writes",
        "Block count",
        "Block size",
        "Inode count",
    }
    parsed: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() in wanted:
            parsed[key.strip()] = value.strip()
    return parsed


DEBUGFS_BANNER = re.compile(r"^(debugfs \d|\s*Using EXT2FS Library version )")
INODE_STAT = re.compile(r"^Inode:\s+(\d+)\s+Type:\s+([A-Za-z]+)", re.MULTILINE)
MISSING_FILE = re.compile(r"^[^\n]*File not found(?: by ext2_lookup)?\s*$", re.IGNORECASE)


def _debugfs_diagnostics(result: CommandResult, scrub: dict[str, str]) -> str:
    lines = [
        line
        for line in _text(result.stderr).splitlines()
        if line.strip() and not DEBUGFS_BANNER.match(line)
    ]
    return _scrub_host_paths("\n".join(lines), scrub)


def _parse_inode_stat(output: bytes) -> dict[str, object] | None:
    match = INODE_STAT.search(_text(output))
    if match is None:
        return None
    return {"inode": int(match.group(1)), "type": match.group(2).lower()}


LS_ENTRY = re.compile(r"^/(\d+)/([0-7]+)/\d+/\d+/(.*?)/(.*)/$")


def _parse_listing(output: bytes) -> tuple[list[dict[str, object]], int]:
    entries: list[dict[str, object]] = []
    skipped = 0
    for line in _text(output).splitlines():
        match = LS_ENTRY.match(line)
        if not match:
            if line.strip():
                skipped += 1
            continue
        inode_text, mode, name, size_text = match.groups()
        if name in (".", ".."):
            continue
        inode = int(inode_text)
        if inode <= 0 or len(mode) != 6:
            skipped += 1
            continue
        file_type = {"04": "directory", "10": "regular", "12": "symlink"}.get(mode[:2], "other")
        size = int(size_text) if size_text.isdigit() else None
        entries.append({"inode": inode, "mode": mode, "name": name, "type": file_type, "size": size})
    return entries, skipped


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")[:48]
    return cleaned or "artifact"


def _entry_signature(entry: dict[str, object]) -> str:
    return json.dumps(
        [
            entry.get("path"),
            entry.get("type"),
            entry.get("size"),
            entry.get("content_sha256"),
            entry.get("content_prefix_sha256"),
        ],
        ensure_ascii=True,
        separators=(",", ":"),
    )


def analyze_partition(
    *,
    role: str,
    filesystem: pathlib.Path,
    debugfs: pathlib.Path,
    output: pathlib.Path,
    save_extracts: bool,
    scrub: dict[str, str],
) -> dict[str, object]:
    stats_result = _debugfs(debugfs, filesystem, "stats")
    stats_text = _scrub_host_paths(_text(stats_result.stdout + stats_result.stderr), scrub)
    stats = _parse_stats(_text(stats_result.stdout))
    stats_diagnostics = _debugfs_diagnostics(stats_result, scrub)
    required_stats = {"Filesystem UUID", "Filesystem state", "Block count", "Block size"}
    if (
        stats_result.returncode != 0
        or stats_result.truncated
        or stats_diagnostics
        or not required_stats.issubset(stats)
    ):
        raise InspectionError(f"debugfs could not inspect {role}: {stats_text.strip()[:300]}")
    listings_dir = output / "listings" / role
    extracts_dir = output / "extracts" / role
    if save_extracts:
        listings_dir.mkdir(parents=True, exist_ok=True)
        extracts_dir.mkdir(parents=True, exist_ok=True)
        (listings_dir / "filesystem-stats.txt").write_text(stats_text, encoding="utf-8")

    probes: list[dict[str, object]] = []
    runtime_observations: list[dict[str, object]] = []
    total_extract_bytes = 0
    total_content_bytes = 0
    total_entries = 0
    for probe_index, (probe_path, recurse) in enumerate(PROBES[role], start=1):
        stat_result = _debugfs(debugfs, filesystem, f"stat {probe_path}")
        stat_text = _scrub_host_paths(_text(stat_result.stdout + stat_result.stderr), scrub)
        stat_diagnostics = _debugfs_diagnostics(stat_result, scrub)
        parsed_stat = _parse_inode_stat(stat_result.stdout)
        probe: dict[str, object] = {"path": probe_path, "entries": []}
        if (
            not stat_result.truncated
            and parsed_stat is None
            and MISSING_FILE.fullmatch(stat_diagnostics)
        ):
            probe.update({"exists": False, "status": "missing"})
            probes.append(probe)
            continue
        if (
            stat_result.returncode != 0
            or stat_result.truncated
            or stat_diagnostics
            or parsed_stat is None
        ):
            probe.update(
                {
                    "exists": None,
                    "status": "unreadable",
                    "command_returncode": stat_result.returncode,
                    "command_truncated": stat_result.truncated,
                    "error": stat_diagnostics or "debugfs returned no valid inode/type record",
                }
            )
            probes.append(probe)
            continue
        if parsed_stat["type"] != "directory":
            probe.update(
                {
                    "exists": True,
                    "status": "unexpected-type",
                    "actual_type": parsed_stat["type"],
                }
            )
            probes.append(probe)
            continue
        probe.update({"exists": True, "status": "inspected", "inode": parsed_stat["inode"]})
        if role == "userdata" or probe_path != "/":
            runtime_observations.append(
                {"path": probe_path, "type": "probe-directory", "size": None}
            )
        listing_result = _debugfs(debugfs, filesystem, f"ls -p {probe_path}")
        listing_text = _scrub_host_paths(_text(listing_result.stdout + listing_result.stderr), scrub)
        if save_extracts:
            listing_name = f"{probe_index:02d}-{_safe_name(probe_path)}.txt"
            (listings_dir / listing_name).write_text(listing_text, encoding="utf-8")
        listing_diagnostics = _debugfs_diagnostics(listing_result, scrub)
        if listing_result.returncode != 0 or listing_result.truncated or listing_diagnostics:
            probe["listing_status"] = "error"
            probe["listing_returncode"] = listing_result.returncode
            probe["listing_truncated"] = listing_result.truncated
            probe["listing_error"] = listing_diagnostics or "debugfs listing command failed"
            probes.append(probe)
            continue
        initial_entries, skipped = _parse_listing(listing_result.stdout)
        if skipped:
            probe["listing_status"] = "unparseable"
            probe["unparsed_lines"] = skipped
            probes.append(probe)
            continue
        probe["listing_status"] = "complete"
        probe["listing_truncated"] = False
        probe["unparsed_lines"] = skipped
        queue: list[tuple[dict[str, object], int, str]] = [
            (entry, 0, f"{probe_path.rstrip('/')}/{entry['name']}") for entry in initial_entries
        ]
        seen_directories: set[int] = set()
        while queue and total_entries < MAX_ENTRIES:
            entry, depth, logical_path = queue.pop(0)
            entry = dict(entry)
            entry["path"] = logical_path
            probe_entries = probe["entries"]
            assert isinstance(probe_entries, list)
            probe_entries.append(entry)
            total_entries += 1
            if role == "userdata" or probe_path != "/":
                runtime_observations.append(entry)
            if recurse and entry["type"] == "directory" and depth < MAX_DIRECTORY_DEPTH:
                inode = int(entry["inode"])
                if inode not in seen_directories:
                    seen_directories.add(inode)
                    child_result = _debugfs(debugfs, filesystem, f"ls -p <{inode}>")
                    child_diagnostics = _debugfs_diagnostics(child_result, scrub)
                    if child_result.returncode != 0 or child_result.truncated or child_diagnostics:
                        errors = probe.setdefault("child_listing_errors", [])
                        assert isinstance(errors, list)
                        errors.append(
                            {
                                "inode": inode,
                                "returncode": child_result.returncode,
                                "truncated": child_result.truncated,
                                "error": child_diagnostics or "debugfs listing command failed",
                            }
                        )
                        continue
                    children, child_skipped = _parse_listing(child_result.stdout)
                    if child_skipped:
                        errors = probe.setdefault("child_listing_errors", [])
                        assert isinstance(errors, list)
                        errors.append(
                            {
                                "inode": inode,
                                "returncode": child_result.returncode,
                                "truncated": False,
                                "error": f"debugfs listing contained {child_skipped} unparseable line(s)",
                            }
                        )
                        continue
                    probe["unparsed_lines"] = int(probe["unparsed_lines"]) + child_skipped
                    for child in children:
                        queue.append((child, depth + 1, f"{logical_path}/{child['name']}"))
            if not recurse or entry["type"] != "regular":
                continue
            if total_content_bytes >= MAX_TOTAL_EXTRACT_BYTES:
                continue
            inode = int(entry["inode"])
            remaining = MAX_TOTAL_EXTRACT_BYTES - total_content_bytes
            limit = min(MAX_EXTRACT_BYTES, remaining)
            content = _debugfs(debugfs, filesystem, f"cat <{inode}>", limit)
            payload = content.stdout[:limit]
            content_diagnostics = _debugfs_diagnostics(content, scrub)
            size = entry.get("size")
            expected_prefix = isinstance(size, int) and size > limit
            expected_truncation = (
                content.stdout_truncated
                and not content.stderr_truncated
                and expected_prefix
                and len(payload) == limit
            )
            complete = (
                content.returncode == 0
                and not content.truncated
                and isinstance(size, int)
                and len(payload) == size
            )
            if content_diagnostics or (not complete and not expected_truncation):
                entry["content_status"] = "error"
                entry["content_returncode"] = content.returncode
                entry["content_truncated"] = content.truncated
                entry["content_error"] = (
                    content_diagnostics or "debugfs content length/status was inconsistent"
                )
                continue
            entry["content_hashed_bytes"] = len(payload)
            if complete:
                entry["content_status"] = "complete"
                entry["content_sha256"] = hashlib.sha256(payload).hexdigest()
            else:
                entry["content_status"] = "prefix-truncated"
                entry["content_prefix_sha256"] = hashlib.sha256(payload).hexdigest()
            total_content_bytes += len(payload)
            if not save_extracts:
                continue
            digest = hashlib.sha256(logical_path.encode("utf-8", errors="backslashreplace")).hexdigest()[:12]
            filename = f"{len(runtime_observations):03d}-{digest}-{_safe_name(str(entry['name']))}"
            (extracts_dir / filename).write_bytes(payload)
            entry["extract"] = f"extracts/{role}/{filename}"
            entry["extract_bytes"] = len(payload)
            entry["extract_truncated"] = not complete
            total_extract_bytes += len(payload)
        if queue:
            probe["entry_limit_reached"] = True
        probes.append(probe)

    return {
        "filesystem": stats,
        "probes": probes,
        "runtime_artifact_signatures": sorted(
            {_entry_signature(entry) for entry in runtime_observations}
        ),
        "extracted_bytes": total_extract_bytes if save_extracts else 0,
        "entry_limit_reached": total_entries >= MAX_ENTRIES,
    }


def inspect_image(
    image: pathlib.Path,
    debugfs: pathlib.Path,
    e2image: pathlib.Path,
    output: pathlib.Path,
    *,
    save_extracts: bool,
    label: str,
) -> dict[str, object]:
    result: dict[str, object] = {"name": image.name, "partitions": {}}
    scrub = {
        str(image.resolve()): f"<{label}-image>",
        str(output.resolve()): "<output>",
    }
    with tempfile.TemporaryDirectory(prefix=".riffboot-boot-evidence-", dir=output.parent) as temporary:
        temporary_path = pathlib.Path(temporary)
        scrub[str(temporary_path.resolve())] = "<temporary>"
        for role, (offset, size) in PARTITIONS.items():
            partition_file = temporary_path / f"{label}-{role}.img"
            layout = make_sparse_partition(image, partition_file, offset, size, e2image)
            partition_result = analyze_partition(
                role=role,
                filesystem=partition_file,
                debugfs=debugfs,
                output=output,
                save_extracts=save_extracts,
                scrub=scrub,
            )
            partition_result["offset_bytes"] = offset
            partition_result["partition_size_bytes"] = size
            partition_result["filesystem_size_bytes"] = layout.filesystem_size
            partition_result["temporary_allocated_bytes"] = partition_file.stat().st_blocks * 512
            result["partitions"][role] = partition_result
            partition_file.unlink()
    return result


def summarize(
    target: dict[str, object],
    baseline: dict[str, object] | None,
    static_comparison: dict[str, object] | None = None,
) -> dict[str, object]:
    runtime_signals: list[str] = []
    metadata_differences: list[str] = []
    for role in PARTITIONS:
        target_partition = target["partitions"][role]
        assert isinstance(target_partition, dict)
        target_signatures = set(target_partition["runtime_artifact_signatures"])
        if baseline is None:
            new_signatures = target_signatures
        else:
            baseline_partition = baseline["partitions"][role]
            assert isinstance(baseline_partition, dict)
            new_signatures = target_signatures - set(baseline_partition["runtime_artifact_signatures"])
            target_stats = target_partition["filesystem"]
            baseline_stats = baseline_partition["filesystem"]
            assert isinstance(target_stats, dict) and isinstance(baseline_stats, dict)
            for field in ("Last mount time", "Last write time", "Mount count", "Lifetime writes"):
                if target_stats.get(field) != baseline_stats.get(field):
                    metadata_differences.append(f"{role}: {field}")
        runtime_signals.extend(f"{role}: {signature}" for signature in sorted(new_signatures))
    if runtime_signals:
        assessment = "android-runtime-artifacts-observed"
        explanation = (
            "Directories or files were observed in bounded Android runtime-log locations"
            + (" that differ from the supplied baseline." if baseline else ".")
            + " They can show that Android reached the component which wrote them, but do not prove a successful boot or working display."
        )
    elif metadata_differences:
        assessment = "filesystem-metadata-change-only"
        explanation = (
            "Only ext4 mount/write metadata differs from the supplied baseline. Changed counters alone do not prove that Android booted."
        )
    else:
        assessment = "no-bounded-runtime-evidence-observed"
        explanation = (
            "No differing files were observed in the bounded locations inspected. This does not prove that the device failed before Android."
        )
    result: dict[str, object] = {
        "assessment": assessment,
        "explanation": explanation,
        "runtime_signals": runtime_signals[:MAX_ENTRIES],
        "filesystem_metadata_differences": metadata_differences,
    }
    if static_comparison is not None:
        differences = [
            role
            for role, comparison in static_comparison.items()
            if isinstance(comparison, dict) and not comparison.get("equal")
        ]
        result["static_partition_differences"] = differences
        result["static_partition_interpretation"] = (
            "A system/vendor difference means the snapshot and baseline regions are not byte-identical. "
            "It does not by itself establish whether corruption, an incomplete flash, or a different source image caused the difference."
            if differences
            else "The fixed system and vendor regions are byte-identical to the supplied baseline."
        )
    return result


def hash_region(path: pathlib.Path, offset: int, size: int) -> str:
    digest = hashlib.sha256()
    remaining = size
    with path.open("rb", buffering=0) as stream:
        stream.seek(offset)
        while remaining:
            chunk = stream.read(min(8 * 1024 * 1024, remaining))
            if not chunk:
                raise InspectionError("short read while hashing a fixed partition region")
            digest.update(chunk)
            remaining -= len(chunk)
    return digest.hexdigest()


def compare_static_partitions(
    image: pathlib.Path, baseline: pathlib.Path
) -> dict[str, object]:
    comparisons: dict[str, object] = {}
    print("Comparing fixed system/vendor regions against the baseline...", file=sys.stderr, flush=True)
    for role, (offset, size) in BASELINE_COMPARE_PARTITIONS.items():
        print(f"Hashing {role} region in target and baseline...", file=sys.stderr, flush=True)
        image_sha256 = hash_region(image, offset, size)
        baseline_sha256 = hash_region(baseline, offset, size)
        comparisons[role] = {
            "offset_bytes": offset,
            "size_bytes": size,
            "image_sha256": image_sha256,
            "baseline_sha256": baseline_sha256,
            "equal": image_sha256 == baseline_sha256,
        }
    return comparisons


def choose_debugfs(argument: pathlib.Path | None) -> pathlib.Path:
    if argument is not None:
        candidate = argument
    else:
        aosp_candidate = ROOT / ".work/aosp/out/host/linux-x86/bin/debugfs"
        found = shutil.which("debugfs")
        candidate = aosp_candidate if aosp_candidate.is_file() else pathlib.Path(found) if found else pathlib.Path()
    if not candidate or not candidate.is_file() or not os.access(candidate, os.X_OK):
        raise InspectionError("debugfs was not found or is not executable; use --debugfs PATH")
    version = run_bounded([str(candidate), "-V"], 16 * 1024)
    if version.returncode != 0 or version.truncated or "debugfs " not in _text(version.stdout + version.stderr):
        raise InspectionError("debugfs version check failed")
    return candidate


def choose_e2image(argument: pathlib.Path | None) -> pathlib.Path:
    if argument is not None:
        candidate = argument
    else:
        aosp_candidate = ROOT / ".work/aosp/out/host/linux-x86/bin/e2image"
        found = shutil.which("e2image")
        candidate = aosp_candidate if aosp_candidate.is_file() else pathlib.Path(found) if found else pathlib.Path()
    if not candidate or not candidate.is_file() or not os.access(candidate, os.X_OK):
        raise InspectionError("e2image was not found or is not executable; use --e2image PATH")
    usage = run_bounded([str(candidate)], 16 * 1024)
    usage_text = _text(usage.stdout + usage.stderr)
    if usage.truncated or "e2image" not in usage_text or "-o src_offset" not in usage_text:
        raise InspectionError("e2image does not advertise raw source-offset support")
    return candidate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=pathlib.Path, help="regular raw image or snapshot")
    parser.add_argument("--output", required=True, type=pathlib.Path, help="new evidence directory")
    parser.add_argument("--baseline", type=pathlib.Path, help="optional pristine regular raw image")
    parser.add_argument("--debugfs", type=pathlib.Path, help="read-only debugfs executable")
    parser.add_argument("--e2image", type=pathlib.Path, help="e2image executable with raw offset support")
    args = parser.parse_args(argv)
    output_created = False
    try:
        image_before = validate_regular_file(args.image, "image")
        CHECK_IMAGE.validate(args.image)
        baseline_before = None
        if args.baseline is not None:
            baseline_before = validate_regular_file(args.baseline, "baseline")
            CHECK_IMAGE.validate(args.baseline)
        debugfs = choose_debugfs(args.debugfs)
        e2image = choose_e2image(args.e2image)
        if args.output.exists() or args.output.is_symlink():
            raise InspectionError("output directory already exists; refusing to overwrite it")
        if not args.output.parent.is_dir():
            raise InspectionError("output parent directory does not exist")
        args.output.mkdir(mode=0o700)
        output_created = True

        target = inspect_image(args.image, debugfs, e2image, args.output, save_extracts=True, label="target")
        baseline = (
            inspect_image(
                args.baseline,
                debugfs,
                e2image,
                args.output,
                save_extracts=False,
                label="baseline",
            )
            if args.baseline is not None
            else None
        )
        static_comparison = (
            compare_static_partitions(args.image, args.baseline)
            if args.baseline is not None
            else None
        )
        image_after = args.image.stat()
        if (image_after.st_size, image_after.st_mtime_ns) != (image_before.st_size, image_before.st_mtime_ns):
            raise InspectionError("input image changed during inspection")
        if args.baseline is not None and baseline_before is not None:
            baseline_after = args.baseline.stat()
            if (baseline_after.st_size, baseline_after.st_mtime_ns) != (
                baseline_before.st_size,
                baseline_before.st_mtime_ns,
            ):
                raise InspectionError("baseline image changed during inspection")

        version = run_bounded([str(debugfs), "-V"], 16 * 1024)
        e2image_usage = run_bounded([str(e2image)], 16 * 1024)
        e2image_version = _text(e2image_usage.stdout + e2image_usage.stderr).splitlines()[0]
        report = {
            "schema_version": 1,
            "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "safety": {
                "inputs": "regular non-symlink files opened read-only",
                "mounts_or_block_devices_used": False,
                "debugfs_write_mode_used": False,
            },
            "limits": {
                "command_output_bytes_per_stream": MAX_COMMAND_OUTPUT,
                "extract_bytes_per_file": MAX_EXTRACT_BYTES,
                "extract_bytes_total": MAX_TOTAL_EXTRACT_BYTES,
                "entries": MAX_ENTRIES,
                "directory_depth": MAX_DIRECTORY_DEPTH,
            },
            "debugfs": {"name": debugfs.name, "version": _text(version.stdout + version.stderr).strip()},
            "e2image": {
                "name": e2image.name,
                "version": e2image_version,
                "mode": "raw all-data source-offset extraction",
            },
            "image": target,
            "baseline": baseline,
            "static_partition_comparison": static_comparison,
            "summary": summarize(target, baseline, static_comparison),
        }
        (args.output / "report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        print(f"Boot evidence report written to {args.output / 'report.json'}")
        print(report["summary"]["assessment"])
        return 0
    except (InspectionError, CHECK_IMAGE.ImageError, OSError, subprocess.SubprocessError) as error:
        location = " (partial output retained)" if output_created else ""
        print(f"riffboot: error: {error}{location}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
