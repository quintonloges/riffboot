import hashlib
import importlib.util
import pathlib
import struct
import sys
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "verify_image_content", ROOT / "scripts" / "verify-image-content.py"
)
assert SPEC is not None and SPEC.loader is not None
VERIFY = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = VERIFY
SPEC.loader.exec_module(VERIFY)


def partition_entry(partition_type, start_sector, sector_count):
    return struct.pack(
        "<B3sB3sII", 0, b"\0" * 3, partition_type, b"\0" * 3, start_sector, sector_count
    )


def write_partition_table(stream, sector_number, entries):
    sector = bytearray(VERIFY.CHECK_IMAGE.SECTOR_SIZE)
    for index, entry in enumerate(entries):
        sector[446 + index * 16 : 446 + (index + 1) * 16] = entry
    sector[510:512] = b"\x55\xaa"
    stream.seek(sector_number * VERIFY.CHECK_IMAGE.SECTOR_SIZE)
    stream.write(sector)


class ImageContentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name)
        self.product_out = self.root / "product"
        self.product_out.mkdir()
        self.raw_image = self.root / "disk.img"
        self.partitions = (
            VERIFY.Partition("boot", 1, 2),
            VERIFY.Partition("system", 5, 3),
            VERIFY.Partition("vendor", 10, 1),
        )

    def write_fixture(self, overrides=None):
        overrides = overrides or {}
        self.raw_image.write_bytes(b"\0" * (12 * VERIFY.CHECK_IMAGE.SECTOR_SIZE))
        with self.raw_image.open("r+b") as raw:
            for index, partition in enumerate(self.partitions, start=1):
                content = bytes([index]) * partition.size_bytes
                (self.product_out / f"{partition.name}.img").write_bytes(content)
                raw.seek(partition.offset_bytes)
                raw.write(overrides.get(partition.name, content))

    def test_matching_partitions_return_sha256_evidence(self):
        self.write_fixture()
        evidence = VERIFY.verify_contents(self.raw_image, self.product_out, self.partitions)

        self.assertEqual([item.partition.name for item in evidence], ["boot", "system", "vendor"])
        for index, item in enumerate(evidence, start=1):
            expected = bytes([index]) * item.partition.size_bytes
            self.assertEqual(item.sha256, hashlib.sha256(expected).hexdigest())

    def test_offsets_are_derived_after_layout_validation(self):
        self.raw_image.write_bytes(b"\0" * (12 * VERIFY.CHECK_IMAGE.SECTOR_SIZE))
        with self.raw_image.open("r+b") as raw:
            write_partition_table(
                raw,
                0,
                [partition_entry(0x0C, 1, 2), partition_entry(0x05, 4, 6)],
            )
            write_partition_table(
                raw,
                4,
                [partition_entry(0x83, 1, 2), partition_entry(0x05, 3, 3)],
            )
            write_partition_table(raw, 7, [partition_entry(0x83, 1, 1)])
        validated = []

        partitions = VERIFY.validated_partitions(
            self.raw_image, validate=lambda path: validated.append(path)
        )

        self.assertEqual(validated, [self.raw_image])
        self.assertEqual(
            [(part.name, part.start_sector, part.sector_count) for part in partitions],
            [("boot", 1, 2), ("system", 5, 2), ("vendor", 8, 1)],
        )

    def test_same_layout_with_tampered_partition_is_rejected(self):
        vendor = self.partitions[2]
        tampered = bytearray(bytes([3]) * vendor.size_bytes)
        tampered[-1] ^= 0xFF
        self.write_fixture({"vendor": bytes(tampered)})

        with self.assertRaisesRegex(VERIFY.ContentError, r"vendor partition differs.*byte 511"):
            VERIFY.verify_contents(self.raw_image, self.product_out, self.partitions)

    def test_stale_same_sized_product_image_is_rejected(self):
        self.write_fixture()
        system = self.partitions[1]
        (self.product_out / "system.img").write_bytes(b"S" * system.size_bytes)

        with self.assertRaisesRegex(VERIFY.ContentError, "system partition differs"):
            VERIFY.verify_contents(self.raw_image, self.product_out, self.partitions)

    def test_missing_and_wrong_sized_partition_images_are_rejected(self):
        self.write_fixture()
        (self.product_out / "boot.img").unlink()
        with self.assertRaisesRegex(VERIFY.ContentError, "partition image not found"):
            VERIFY.verify_contents(self.raw_image, self.product_out, self.partitions)

        (self.product_out / "boot.img").write_bytes(b"too short")
        with self.assertRaisesRegex(VERIFY.ContentError, "boot.img is 9 bytes"):
            VERIFY.verify_contents(self.raw_image, self.product_out, self.partitions)


if __name__ == "__main__":
    unittest.main()
