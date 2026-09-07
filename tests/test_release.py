import pathlib
import shutil
import struct
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
IMAGE_SIZE = 15_360_000_000
SECTOR_SIZE = 512


def entry(partition_type: int, start: int, sectors: int) -> bytes:
    return struct.pack("<B3sB3sII", 0, b"\0" * 3, partition_type, b"\0" * 3, start, sectors)


def write_sector(stream, number: int, entries: list[bytes]) -> None:
    sector = bytearray(SECTOR_SIZE)
    for index, partition in enumerate(entries):
        sector[446 + index * 16 : 446 + (index + 1) * 16] = partition
    sector[510:512] = b"\x55\xaa"
    stream.seek(number * SECTOR_SIZE)
    stream.write(sector)


def create_layout(path: pathlib.Path, link_sizes: tuple[int, int] = (825_344, 36_864)) -> None:
    extended_start = 264_192
    second_ebr = extended_start + 6_293_504
    third_ebr = extended_start + 7_081_984
    with path.open("wb") as stream:
        stream.truncate(IMAGE_SIZE)
        write_sector(
            stream,
            0,
            [
                entry(0x0C, 2_048, 262_144),
                entry(0x05, extended_start, 7_118_848),
                entry(0x83, 7_383_040, 22_616_960),
            ],
        )
        write_sector(
            stream,
            extended_start,
            [
                entry(0x83, 2_048, 6_291_456),
                entry(0x05, second_ebr - extended_start, link_sizes[0]),
            ],
        )
        write_sector(
            stream,
            second_ebr,
            [
                entry(0x83, 2_048, 786_432),
                entry(0x05, third_ebr - extended_start, link_sizes[1]),
            ],
        )
        write_sector(stream, third_ebr, [entry(0x83, 2_048, 32_768)])


class ImageValidationTests(unittest.TestCase):
    def run_validator(self, image: pathlib.Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(ROOT / "scripts/check-image.py"), str(image)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

    def test_rejects_overlapping_userdata(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "overlap.img"
            create_layout(image)
            with image.open("r+b") as stream:
                stream.seek(446 + 2 * 16 + 8)
                stream.write(struct.pack("<I", 2048))
            result = subprocess.run([str(ROOT / "scripts/check-image.py"), str(image)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("userdata", result.stderr)

    def test_rejects_cyclic_extended_partition_chain(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "cycle.img"
            create_layout(image)
            with image.open("r+b") as stream:
                stream.seek((264_192 + 6_293_504) * 512 + 446 + 16 + 8)
                stream.write(struct.pack("<I", 6_293_504))
            result = subprocess.run([str(ROOT / "scripts/check-image.py"), str(image)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)

    def test_accepts_expected_raspberry_vanilla_partition_geometry(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "image.img"
            create_layout(image)
            result = subprocess.run(
                [str(ROOT / "scripts/check-image.py"), str(image)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_accepts_fdisk_next_logical_span_ebr_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "image.img"
            create_layout(image, link_sizes=(788_480, 34_816))

            result = self.run_validator(image)

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_unrecognized_ebr_link_span(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "image.img"
            create_layout(image, link_sizes=(788_479, 34_816))

            result = self.run_validator(image)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("EBR link after partition 5 has size 788479", result.stderr)

    def test_rejects_third_entry_in_intermediate_ebr(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "image.img"
            create_layout(image)
            with image.open("r+b") as stream:
                stream.seek(264_192 * SECTOR_SIZE + 446 + 2 * 16)
                stream.write(entry(0x83, 1, 1))

            result = self.run_validator(image)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unexpected EBR entry 3 after partition 5", result.stderr)

    def test_rejects_fourth_entry_in_intermediate_ebr(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "image.img"
            create_layout(image)
            second_ebr = 264_192 + 6_293_504
            with image.open("r+b") as stream:
                stream.seek(second_ebr * SECTOR_SIZE + 446 + 3 * 16)
                stream.write(entry(0x83, 1, 1))

            result = self.run_validator(image)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unexpected EBR entry 4 after partition 6", result.stderr)

    @unittest.skipUnless(shutil.which("fdisk"), "fdisk is not installed")
    def test_accepts_partition_table_generated_by_host_fdisk(self):
        fdisk_input = """o
n
p
1

+128M
n
e
2

+3476M
n
l

+3072M
n
l

+384M
n
l

+16M
n
p
3


t
1
c
a
1
w
"""
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "fdisk.img"
            with image.open("wb") as stream:
                stream.truncate(IMAGE_SIZE)
            generated = subprocess.run(
                [shutil.which("fdisk"), str(image)],
                input=fdisk_input,
                capture_output=True,
                text=True,
            )
            self.assertEqual(generated.returncode, 0, generated.stderr)

            result = self.run_validator(image)

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_an_arbitrary_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "not-an-image.img"
            image.write_bytes(b"not an image")
            result = subprocess.run(
                [str(ROOT / "scripts/check-image.py"), str(image)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid raw image", result.stderr)


class FailureSafeReleaseTests(unittest.TestCase):
    def test_diagnostics_cannot_be_packaged_as_user_or_usb(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = pathlib.Path(temporary) / "out"
            for variant, media in [("user", "sd"), ("userdebug", "usb")]:
                with self.subTest(variant=variant, media=media):
                    result = subprocess.run(
                        [str(ROOT / "scripts/release.sh"), "--image", "/nonexistent.img",
                         "--product", "riffboot_rpi5_diagnostics", "--variant", variant,
                         "--boot-media", media, "--output-dir", str(output)],
                        cwd=ROOT, capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("userdebug" if variant == "user" else "boot-media", result.stderr)
                    self.assertFalse(output.exists())

    def test_missing_resolved_workspace_publishes_no_artifacts(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            image = temporary_path / "RaspberryVanillaAOSP17-20260905-riffboot_rpi5.img"
            output = temporary_path / "out"
            create_layout(image)
            result = subprocess.run(
                [
                    str(ROOT / "scripts/release.sh"),
                    "--workspace",
                    str(temporary_path / "missing-workspace"),
                    "--image",
                    str(image),
                    "--product",
                    "riffboot_rpi5",
                    "--variant",
                    "user",
                    "--boot-media",
                    "usb",
                    "--output-dir",
                    str(output),
                    "--allow-dirty",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("workspace", result.stderr)
            self.assertEqual(list(output.glob("*")), [])

    def test_rejects_mislabeled_product_before_publishing(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            image = temporary_path / "RaspberryVanillaAOSP17-20260905-riffboot_rpi5.img"
            output = temporary_path / "out"
            create_layout(image)
            result = subprocess.run(
                [
                    str(ROOT / "scripts/release.sh"),
                    "--workspace",
                    str(temporary_path / "missing-workspace"),
                    "--image",
                    str(image),
                    "--product",
                    "riffboot_rpi5_sd",
                    "--variant",
                    "user",
                    "--boot-media",
                    "sd",
                    "--output-dir",
                    str(output),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not match product", result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
