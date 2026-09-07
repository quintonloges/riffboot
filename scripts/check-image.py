#!/usr/bin/env python3
"""Validate the fixed Raspberry Vanilla raw disk layout used by RiffBoot."""

from __future__ import annotations

import argparse
import pathlib
import struct
import sys


IMAGE_SIZE = 15_360_000_000
SECTOR_SIZE = 512
EXPECTED_LOGICAL_SECTORS = (6_291_456, 786_432, 32_768)
EXPECTED_EBR_LINK_STARTS = (6_293_504, 7_081_984)


class ImageError(RuntimeError):
    pass


def partition_entry(sector: bytes, index: int) -> tuple[int, int, int]:
    offset = 446 + index * 16
    entry = sector[offset : offset + 16]
    return entry[4], struct.unpack_from("<I", entry, 8)[0], struct.unpack_from("<I", entry, 12)[0]


def read_sector(stream, sector_number: int) -> bytes:
    stream.seek(sector_number * SECTOR_SIZE)
    data = stream.read(SECTOR_SIZE)
    if len(data) != SECTOR_SIZE:
        raise ImageError(f"could not read sector {sector_number}")
    return data


def validate(path: pathlib.Path) -> None:
    size = path.stat().st_size
    if size != IMAGE_SIZE:
        raise ImageError(f"image size is {size}, expected {IMAGE_SIZE} bytes")

    with path.open("rb") as stream:
        mbr = read_sector(stream, 0)
        if mbr[510:512] != b"\x55\xaa":
            raise ImageError("missing MBR 0x55aa signature")
        p1_type, p1_start, p1_size = partition_entry(mbr, 0)
        p2_type, p2_start, p2_size = partition_entry(mbr, 1)
        p3_type, p3_start, p3_size = partition_entry(mbr, 2)
        if (p1_type, p1_start, p1_size) != (0x0C, 2_048, 262_144):
            raise ImageError("partition 1 is not the expected 128 MiB FAT32 boot partition")
        if p2_type not in (0x05, 0x0F) or (p2_start, p2_size) != (264_192, 7_118_848):
            raise ImageError("partition 2 is not the expected extended partition")
        if (p3_type, p3_start, p3_size) != (0x83, 7_383_040, 22_616_960):
            raise ImageError("partition 3 is not the expected non-overlapping userdata partition")
        if any(mbr[494:510]):
            raise ImageError("unexpected fourth primary partition")

        extended_end = p2_start + p2_size
        ebr_sector = p2_start
        seen_ebrs: set[int] = set()
        for logical_index, expected_size in enumerate(EXPECTED_LOGICAL_SECTORS):
            index = logical_index + 5
            if ebr_sector in seen_ebrs:
                raise ImageError(f"cyclic EBR chain at sector {ebr_sector}")
            if not p2_start <= ebr_sector < extended_end:
                raise ImageError(f"EBR for partition {index} is outside the extended partition")
            seen_ebrs.add(ebr_sector)
            ebr = read_sector(stream, ebr_sector)
            if ebr[510:512] != b"\x55\xaa":
                raise ImageError(f"missing EBR signature for partition {index}")
            logical_type, logical_start, logical_size = partition_entry(ebr, 0)
            if logical_type != 0x83 or logical_start != 2_048 or logical_size != expected_size:
                raise ImageError(
                    f"partition {index} has type/size {logical_type:#x}/{logical_size}; "
                    f"expected Linux/{expected_size} sectors"
                )
            logical_end = ebr_sector + logical_start + logical_size
            if logical_end > extended_end:
                raise ImageError(f"partition {index} extends outside the extended partition")
            if index < 7:
                for unused_entry in (2, 3):
                    entry_offset = 446 + unused_entry * 16
                    if any(ebr[entry_offset : entry_offset + 16]):
                        raise ImageError(
                            f"unexpected EBR entry {unused_entry + 1} after partition {index}"
                        )
                link_type, link_start, link_size = partition_entry(ebr, 1)
                expected_link_start = EXPECTED_EBR_LINK_STARTS[logical_index]
                if link_type not in (0x05, 0x0F) or link_start != expected_link_start:
                    raise ImageError(f"missing EBR link after partition {index}")
                next_partition_span = 2_048 + EXPECTED_LOGICAL_SECTORS[logical_index + 1]
                remaining_container_span = p2_size - link_start
                allowed_link_sizes = {next_partition_span, remaining_container_span}
                if link_size not in allowed_link_sizes:
                    expected = " or ".join(str(value) for value in sorted(allowed_link_sizes))
                    raise ImageError(
                        f"EBR link after partition {index} has size {link_size}; "
                        f"expected {expected} sectors"
                    )
                if link_start + link_size > p2_size:
                    raise ImageError(
                        f"EBR link after partition {index} exceeds the extended partition"
                    )
                next_ebr_sector = p2_start + link_start
                if next_ebr_sector in seen_ebrs:
                    raise ImageError(f"cyclic EBR chain after partition {index}")
                ebr_sector = next_ebr_sector
            elif any(ebr[462:510]):
                raise ImageError("unexpected partition after metadata")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=pathlib.Path)
    args = parser.parse_args()
    try:
        validate(args.image)
    except (ImageError, OSError) as error:
        print(f"riffboot: error: invalid raw image: {error}", file=sys.stderr)
        return 1
    print(f"Raspberry Vanilla image layout validated: {args.image}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
