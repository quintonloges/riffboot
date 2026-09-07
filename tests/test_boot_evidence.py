import importlib.util
import hashlib
import io
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/inspect-boot-evidence.py"
SECTOR_SIZE = 512
IMAGE_SIZE = 15_360_000_000


def load_inspector():
    spec = importlib.util.spec_from_file_location("inspect_boot_evidence", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


INSPECTOR = load_inspector()


def entry(partition_type: int, start: int, sectors: int) -> bytes:
    return struct.pack("<B3sB3sII", 0, b"\0" * 3, partition_type, b"\0" * 3, start, sectors)


def write_sector(stream, number: int, entries: list[bytes]) -> None:
    sector = bytearray(SECTOR_SIZE)
    for index, partition in enumerate(entries):
        sector[446 + index * 16 : 446 + (index + 1) * 16] = partition
    sector[510:512] = b"\x55\xaa"
    stream.seek(number * SECTOR_SIZE)
    stream.write(sector)


def create_layout(path: pathlib.Path) -> None:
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
            [entry(0x83, 2_048, 6_291_456), entry(0x05, 6_293_504, 825_344)],
        )
        write_sector(
            stream,
            second_ebr,
            [entry(0x83, 2_048, 786_432), entry(0x05, 7_081_984, 36_864)],
        )
        write_sector(stream, third_ebr, [entry(0x83, 2_048, 32_768)])


def copy_into(source: pathlib.Path, destination: pathlib.Path, offset: int) -> None:
    with source.open("rb") as source_stream, destination.open("r+b") as destination_stream:
        destination_stream.seek(offset)
        shutil.copyfileobj(source_stream, destination_stream, 1024 * 1024)


def sampled_bytes(path: pathlib.Path) -> tuple[bytes, ...]:
    offsets = (0, INSPECTOR.PARTITIONS["metadata"][0], INSPECTOR.PARTITIONS["userdata"][0])
    with path.open("rb") as stream:
        samples = []
        for offset in offsets:
            stream.seek(offset)
            samples.append(stream.read(4096))
    return tuple(samples)


@unittest.skipUnless(
    shutil.which("mke2fs") and shutil.which("debugfs") and shutil.which("e2image"),
    "e2fsprogs is required",
)
class BootEvidenceTests(unittest.TestCase):
    def make_image(self, directory: pathlib.Path, *, large_log: bool = False) -> pathlib.Path:
        image = directory / "snapshot.img"
        create_layout(image)
        userdata_root = directory / "userdata-root"
        (userdata_root / "system/dropbox").mkdir(parents=True)
        (userdata_root / "misc/bootstat").mkdir(parents=True)
        (userdata_root / "tombstones").mkdir()
        (userdata_root / "anr").mkdir()
        (userdata_root / "misc/logd").mkdir()
        diagnostic = userdata_root / "misc/riffboot-diagnostics/capture-001/after-30-seconds"
        diagnostic.mkdir(parents=True)
        (diagnostic / "dmesg.txt").write_bytes(b"diagnostic kernel evidence\n")
        malicious = userdata_root / "system/dropbox/$(touch INJECTED)"
        malicious.write_text("runtime evidence\n", encoding="utf-8")
        if large_log:
            (userdata_root / "misc/logd/logcat").write_bytes(b"x" * (INSPECTOR.MAX_EXTRACT_BYTES + 4096))
        userdata = directory / "userdata.ext4"
        subprocess.run(
            ["mke2fs", "-q", "-t", "ext4", "-d", str(userdata_root), "-F", str(userdata), "32M"],
            check=True,
            capture_output=True,
        )
        metadata_root = directory / "metadata-root"
        (metadata_root / "ota").mkdir(parents=True)
        metadata = directory / "metadata.ext4"
        subprocess.run(
            ["mke2fs", "-q", "-t", "ext4", "-d", str(metadata_root), "-F", str(metadata), "16M"],
            check=True,
            capture_output=True,
        )
        copy_into(userdata, image, INSPECTOR.PARTITIONS["userdata"][0])
        copy_into(metadata, image, INSPECTOR.PARTITIONS["metadata"][0])
        return image

    def run_inspector(self, image: pathlib.Path, output: pathlib.Path, cwd: pathlib.Path):
        return subprocess.run(
            [
                "python3",
                str(SCRIPT),
                "--image",
                str(image),
                "--output",
                str(output),
                "--debugfs",
                shutil.which("debugfs"),
                "--e2image",
                shutil.which("e2image"),
            ],
            cwd=cwd,
            capture_output=True,
            text=True,
        )

    def test_rejects_wrong_layout_without_creating_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            image = temporary_path / "wrong.img"
            image.write_bytes(b"not a disk")
            output = temporary_path / "evidence"
            result = self.run_inspector(image, output, temporary_path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("image size", result.stderr)
            self.assertFalse(output.exists())

    def test_rejects_unbounded_superblock_geometry_before_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = pathlib.Path(temporary) / "superblock.img"
            data = bytearray(2048)
            struct.pack_into("<H", data, 1024 + 0x38, 0xEF53)
            struct.pack_into("<I", data, 1024 + 0x04, 1)
            struct.pack_into("<I", data, 1024 + 0x18, 0xFFFFFFFF)
            image.write_bytes(data)
            with image.open("rb") as stream:
                with self.assertRaisesRegex(INSPECTOR.InspectionError, "exponent"):
                    INSPECTOR.read_ext4_layout(stream.fileno(), 0, 2048)
            struct.pack_into("<I", data, 1024 + 0x18, 0)
            struct.pack_into("<I", data, 1024 + 0x04, 4)
            image.write_bytes(data)
            with image.open("rb") as stream:
                with self.assertRaisesRegex(INSPECTOR.InspectionError, "outside"):
                    INSPECTOR.read_ext4_layout(stream.fileno(), 0, 2048)

    def test_timeout_applies_after_child_closes_output_streams(self):
        with self.assertRaisesRegex(INSPECTOR.InspectionError, "timed out"):
            INSPECTOR.run_bounded(
                [sys.executable, "-c", "import os,time; os.close(1); os.close(2); time.sleep(5)"],
                timeout_seconds=0.1,
            )

    def test_refuses_non_regular_input_and_existing_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            fifo = temporary_path / "snapshot.fifo"
            os.mkfifo(fifo)
            with self.assertRaisesRegex(INSPECTOR.InspectionError, "regular"):
                INSPECTOR.validate_regular_file(fifo, "image")

            image = self.make_image(temporary_path)
            output = temporary_path / "evidence"
            output.mkdir()
            marker = output / "keep"
            marker.write_text("untouched", encoding="utf-8")
            result = self.run_inspector(image, output, temporary_path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("refusing to overwrite", result.stderr)
            self.assertEqual(marker.read_text(encoding="utf-8"), "untouched")

    def test_read_only_bounded_extract_and_inode_safe_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            image = self.make_image(temporary_path, large_log=True)
            image.chmod(0o444)
            before = (
                image.stat().st_size,
                image.stat().st_mtime_ns,
                sampled_bytes(image),
            )
            output = temporary_path / "evidence"
            result = self.run_inspector(image, output, temporary_path)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((temporary_path / "INJECTED").exists())
            after = (image.stat().st_size, image.stat().st_mtime_ns, sampled_bytes(image))
            self.assertEqual(before, after)

            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["summary"]["assessment"], "android-runtime-artifacts-observed")
            self.assertFalse(report["safety"]["debugfs_write_mode_used"])
            self.assertEqual(report["e2image"]["mode"], "raw all-data source-offset extraction")
            self.assertNotIn(str(temporary_path), json.dumps(report))
            extracts = list((output / "extracts/userdata").iterdir())
            self.assertTrue(extracts)
            self.assertLessEqual(sum(path.stat().st_size for path in extracts), INSPECTOR.MAX_TOTAL_EXTRACT_BYTES)
            self.assertTrue(any(path.stat().st_size == INSPECTOR.MAX_EXTRACT_BYTES for path in extracts))
            self.assertTrue(all("$(" not in path.name for path in extracts))
            self.assertTrue(any(path.read_bytes() == b"diagnostic kernel evidence\n" for path in extracts))

    def test_baseline_prevents_counter_only_boot_claim(self):
        target = {
            "partitions": {
                role: {
                    "runtime_artifact_signatures": [],
                    "filesystem": {"Mount count": "2" if role == "userdata" else "0"},
                }
                for role in INSPECTOR.PARTITIONS
            }
        }
        baseline = {
            "partitions": {
                role: {"runtime_artifact_signatures": [], "filesystem": {"Mount count": "0"}}
                for role in INSPECTOR.PARTITIONS
            }
        }
        summary = INSPECTOR.summarize(target, baseline)
        self.assertEqual(summary["assessment"], "filesystem-metadata-change-only")
        self.assertIn("do not prove", summary["explanation"])

    def test_unreadable_stat_is_not_mislabeled_as_existing(self):
        stats = INSPECTOR.CommandResult(
            b"Filesystem UUID: test\nFilesystem state: clean\nBlock count: 10\nBlock size: 4096\n",
            b"debugfs 1.46.5\n",
            0,
            False,
            False,
        )
        unreadable = INSPECTOR.CommandResult(
            b"",
            b"debugfs 1.46.5\nInput/output error while reading inode\n",
            0,
            False,
            False,
        )
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            with mock.patch.dict(
                INSPECTOR.PROBES,
                {"userdata": (("/misc/bootstat", True),)},
            ), mock.patch.object(INSPECTOR, "_debugfs", side_effect=[stats, unreadable]):
                result = INSPECTOR.analyze_partition(
                    role="userdata",
                    filesystem=temporary_path / "unused.ext4",
                    debugfs=pathlib.Path("debugfs"),
                    output=temporary_path / "output",
                    save_extracts=False,
                    scrub={},
                )
        probe = result["probes"][0]
        self.assertIsNone(probe["exists"])
        self.assertEqual(probe["status"], "unreadable")
        self.assertEqual(result["runtime_artifact_signatures"], [])

    def test_content_error_is_recorded_without_a_digest(self):
        def command(stdout=b"", stderr=b"debugfs 1.46.5\n", returncode=0):
            return INSPECTOR.CommandResult(stdout, stderr, returncode, False, False)

        results = [
            command(b"Filesystem UUID: test\nFilesystem state: clean\nBlock count: 10\nBlock size: 4096\n"),
            command(b"Inode: 12   Type: directory\n"),
            command(b"/13/100600/0/0/boot-log/4/\n"),
            command(stderr=b"debugfs 1.46.5\nI/O error while reading file\n"),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            with mock.patch.dict(
                INSPECTOR.PROBES,
                {"userdata": (("/misc/bootstat", True),)},
            ), mock.patch.object(INSPECTOR, "_debugfs", side_effect=results):
                result = INSPECTOR.analyze_partition(
                    role="userdata",
                    filesystem=temporary_path / "unused.ext4",
                    debugfs=pathlib.Path("debugfs"),
                    output=temporary_path / "output",
                    save_extracts=False,
                    scrub={},
                )
        artifact = result["probes"][0]["entries"][0]
        self.assertEqual(artifact["content_status"], "error")
        self.assertNotIn("content_sha256", artifact)
        self.assertNotIn("content_prefix_sha256", artifact)

    def test_unparseable_listing_is_not_used_as_inode_evidence(self):
        def command(stdout=b"", stderr=b"debugfs 1.46.5\n", returncode=0):
            return INSPECTOR.CommandResult(stdout, stderr, returncode, False, False)

        results = [
            command(b"Filesystem UUID: test\nFilesystem state: clean\nBlock count: 10\nBlock size: 4096\n"),
            command(b"Inode: 12   Type: directory\n"),
            command(b"/13/100600/0/0/apparent-log/4/\nforged continuation\n"),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            with mock.patch.dict(
                INSPECTOR.PROBES,
                {"userdata": (("/misc/bootstat", True),)},
            ), mock.patch.object(INSPECTOR, "_debugfs", side_effect=results):
                result = INSPECTOR.analyze_partition(
                    role="userdata",
                    filesystem=temporary_path / "unused.ext4",
                    debugfs=pathlib.Path("debugfs"),
                    output=temporary_path / "output",
                    save_extracts=False,
                    scrub={},
                )
        probe = result["probes"][0]
        self.assertEqual(probe["listing_status"], "unparseable")
        self.assertEqual(probe["entries"], [])
        self.assertFalse(any("apparent-log" in value for value in result["runtime_artifact_signatures"]))

    def test_hash_region_is_bounded_to_requested_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "regions.bin"
            path.write_bytes(b"prefix" + b"system" + b"suffix")
            digest = INSPECTOR.hash_region(path, len(b"prefix"), len(b"system"))
        self.assertEqual(digest, hashlib.sha256(b"system").hexdigest())

    def test_static_comparison_localizes_difference_without_calling_its_cause(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            target = temporary_path / "target.img"
            baseline = temporary_path / "baseline.img"
            target.write_bytes(b"0same1")
            baseline.write_bytes(b"0diff2")
            with mock.patch.object(
                INSPECTOR,
                "BASELINE_COMPARE_PARTITIONS",
                {"system": (1, 4)},
            ), mock.patch("sys.stderr", new_callable=io.StringIO):
                comparison = INSPECTOR.compare_static_partitions(target, baseline)
        self.assertFalse(comparison["system"]["equal"])
        summary = INSPECTOR.summarize(
            {
                "partitions": {
                    role: {"runtime_artifact_signatures": [], "filesystem": {}}
                    for role in INSPECTOR.PARTITIONS
                }
            },
            {
                "partitions": {
                    role: {"runtime_artifact_signatures": [], "filesystem": {}}
                    for role in INSPECTOR.PARTITIONS
                }
            },
            comparison,
        )
        self.assertEqual(summary["static_partition_differences"], ["system"])
        self.assertIn("does not by itself establish", summary["static_partition_interpretation"])


if __name__ == "__main__":
    unittest.main()
