#!/usr/bin/env python3
"""Verify that a raw image contains the selected product partition images."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import importlib.util
import pathlib
import sys
from typing import Callable, Iterable


SCRIPT_DIR = pathlib.Path(__file__).resolve().parent


def load_layout_validator():
    path = SCRIPT_DIR / "check-image.py"
    spec = importlib.util.spec_from_file_location("riffboot_check_image", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load image layout validator: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK_IMAGE = load_layout_validator()


class ContentError(RuntimeError):
    pass


@dataclass(frozen=True)
class Partition:
    name: str
    start_sector: int
    sector_count: int

    @property
    def offset_bytes(self) -> int:
        return self.start_sector * CHECK_IMAGE.SECTOR_SIZE

    @property
    def size_bytes(self) -> int:
        return self.sector_count * CHECK_IMAGE.SECTOR_SIZE


@dataclass(frozen=True)
class Evidence:
    partition: Partition
    sha256: str


def validated_partitions(
    raw_image: pathlib.Path,
    validate: Callable[[pathlib.Path], None] = CHECK_IMAGE.validate,
) -> tuple[Partition, Partition, Partition]:
    """Validate the disk layout, then derive payload locations from its tables."""
    validate(raw_image)
    with raw_image.open("rb") as stream:
        mbr = CHECK_IMAGE.read_sector(stream, 0)
        _, boot_start, boot_sectors = CHECK_IMAGE.partition_entry(mbr, 0)
        _, extended_start, _ = CHECK_IMAGE.partition_entry(mbr, 1)

        first_ebr = CHECK_IMAGE.read_sector(stream, extended_start)
        _, system_relative_start, system_sectors = CHECK_IMAGE.partition_entry(first_ebr, 0)
        _, vendor_ebr_relative_start, _ = CHECK_IMAGE.partition_entry(first_ebr, 1)

        vendor_ebr_sector = extended_start + vendor_ebr_relative_start
        vendor_ebr = CHECK_IMAGE.read_sector(stream, vendor_ebr_sector)
        _, vendor_relative_start, vendor_sectors = CHECK_IMAGE.partition_entry(vendor_ebr, 0)

    return (
        Partition("boot", boot_start, boot_sectors),
        Partition("system", extended_start + system_relative_start, system_sectors),
        Partition("vendor", vendor_ebr_sector + vendor_relative_start, vendor_sectors),
    )


def compare_partition(
    raw_stream,
    partition_image: pathlib.Path,
    partition: Partition,
    block_size: int = 1024 * 1024,
) -> Evidence:
    if not partition_image.is_file():
        raise ContentError(f"partition image not found: {partition_image}")
    actual_size = partition_image.stat().st_size
    if actual_size != partition.size_bytes:
        raise ContentError(
            f"{partition.name}.img is {actual_size} bytes; "
            f"validated partition is {partition.size_bytes} bytes"
        )

    expected_hash = hashlib.sha256()
    raw_hash = hashlib.sha256()
    first_mismatch: int | None = None
    remaining = partition.size_bytes
    compared = 0
    raw_stream.seek(partition.offset_bytes)

    with partition_image.open("rb") as expected_stream:
        while remaining:
            amount = min(block_size, remaining)
            expected = expected_stream.read(amount)
            actual = raw_stream.read(amount)
            if len(expected) != amount:
                raise ContentError(f"short read from partition image: {partition_image}")
            if len(actual) != amount:
                raise ContentError(
                    f"short read from raw image in {partition.name} at byte {compared}"
                )
            expected_hash.update(expected)
            raw_hash.update(actual)
            if first_mismatch is None and expected != actual:
                first_mismatch = compared + next(
                    index for index, pair in enumerate(zip(expected, actual)) if pair[0] != pair[1]
                )
            compared += amount
            remaining -= amount

    expected_digest = expected_hash.hexdigest()
    raw_digest = raw_hash.hexdigest()
    if first_mismatch is not None:
        raise ContentError(
            f"{partition.name} partition differs at partition byte {first_mismatch}; "
            f"input_sha256={expected_digest} raw_partition_sha256={raw_digest}"
        )
    return Evidence(partition, expected_digest)


def verify_contents(
    raw_image: pathlib.Path,
    product_out: pathlib.Path,
    partitions: Iterable[Partition],
) -> list[Evidence]:
    if not raw_image.is_file():
        raise ContentError(f"raw image not found: {raw_image}")
    evidence = []
    with raw_image.open("rb") as raw_stream:
        for partition in partitions:
            evidence.append(
                compare_partition(raw_stream, product_out / f"{partition.name}.img", partition)
            )
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_image", type=pathlib.Path)
    parser.add_argument(
        "--product-out",
        required=True,
        type=pathlib.Path,
        help="AOSP product output directory containing boot.img, system.img, and vendor.img",
    )
    args = parser.parse_args()

    try:
        partitions = validated_partitions(args.raw_image)
        evidence = verify_contents(args.raw_image, args.product_out, partitions)
    except (CHECK_IMAGE.ImageError, ContentError, OSError) as error:
        print(f"riffboot: error: image content verification failed: {error}", file=sys.stderr)
        return 1

    for item in evidence:
        print(f"{item.partition.name}_offset_bytes={item.partition.offset_bytes}")
        print(f"{item.partition.name}_size_bytes={item.partition.size_bytes}")
        print(f"{item.partition.name}_sha256={item.sha256}")
    print(f"Raw image partition contents match product images: {args.raw_image}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
