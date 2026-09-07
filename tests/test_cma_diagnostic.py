import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/make-cma-diagnostic.py"
SPEC = importlib.util.spec_from_file_location("make_cma_diagnostic", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
CMA = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CMA
SPEC.loader.exec_module(CMA)


class CommandLineTests(unittest.TestCase):
    def test_appends_exact_argument_to_pristine_command_line(self):
        result = CMA.append_experiment_argument(CMA.PRISTINE_CMDLINE)

        self.assertEqual(
            result,
            CMA.PRISTINE_CMDLINE[:-1] + b" cma=320M@0-1G\n",
        )
        self.assertEqual(result.count(b"cma=320M@0-1G"), 1)

    def test_rejects_nonpristine_command_line(self):
        for value in (
            CMA.PRISTINE_CMDLINE + b" ",
            CMA.PRISTINE_CMDLINE.replace(b"permissive", b"enforcing"),
            CMA.PRISTINE_CMDLINE[:-1] + b" cma=320M@0-1G\n",
        ):
            with self.subTest(value=value):
                with self.assertRaises(CMA.ExperimentError):
                    CMA.append_experiment_argument(value)


class InputAndOutputSafetyTests(unittest.TestCase):
    def test_rejects_nonregular_and_symlink_baselines(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            regular = root / "regular.img"
            regular.write_bytes(b"image")
            symlink = root / "symlink.img"
            symlink.symlink_to(regular)

            with self.assertRaisesRegex(CMA.ExperimentError, "symlink"):
                CMA.lstat_regular(symlink, "baseline")
            with self.assertRaisesRegex(CMA.ExperimentError, "not a regular file"):
                CMA.lstat_regular(root, "baseline")

    def test_refuses_existing_final_including_dangling_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = pathlib.Path(temporary)
            paths = CMA.output_paths(output)
            paths["experiment"].symlink_to(output / "missing-target")

            with self.assertRaisesRegex(CMA.ExperimentError, "refusing to replace"):
                CMA.refuse_existing_finals(paths)

    def test_publication_race_rolls_back_only_outputs_it_created(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            staged_root = root / "staged"
            final_root = root / "final"
            staged_root.mkdir()
            final_root.mkdir()
            names = ("raw", "compressed", "checksum", "experiment")
            staged = {name: staged_root / name for name in names}
            finals = {name: final_root / name for name in names}
            for name, path in staged.items():
                path.write_text(name, encoding="utf-8")
            finals["compressed"].write_text("racing writer", encoding="utf-8")

            with self.assertRaisesRegex(CMA.ExperimentError, "appeared during publication"):
                CMA.publish_no_replace(staged, finals)

            self.assertFalse(finals["raw"].exists())
            self.assertEqual(finals["compressed"].read_text(encoding="utf-8"), "racing writer")
            self.assertFalse(finals["checksum"].exists())
            self.assertFalse(finals["experiment"].exists())

    def test_rejects_absent_or_wrong_parent_provenance(self):
        original_build_info = CMA.PARENT_BUILD_INFO
        original_manifest = CMA.PARENT_SOURCE_MANIFEST
        try:
            with tempfile.TemporaryDirectory() as temporary:
                root = pathlib.Path(temporary)
                CMA.PARENT_BUILD_INFO = root / "missing-build-info.txt"
                CMA.PARENT_SOURCE_MANIFEST = root / "missing-manifest.xml"
                with self.assertRaisesRegex(CMA.ExperimentError, "does not exist"):
                    CMA.validate_provenance()

                CMA.PARENT_BUILD_INFO.write_bytes(b"wrong")
                CMA.PARENT_SOURCE_MANIFEST.write_bytes(b"wrong")
                with self.assertRaisesRegex(CMA.ExperimentError, "SHA-256"):
                    CMA.validate_provenance()
        finally:
            CMA.PARENT_BUILD_INFO = original_build_info
            CMA.PARENT_SOURCE_MANIFEST = original_manifest

    def test_parent_copy_is_writable_and_has_a_distinct_inode(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            parent = root / "parent.img"
            child = root / "child.img"
            parent.write_bytes(b"parent contents")
            parent.chmod(0o444)

            CMA.copy_parent(parent, child)

            self.assertNotEqual(
                (parent.stat().st_dev, parent.stat().st_ino),
                (child.stat().st_dev, child.stat().st_ino),
            )
            self.assertTrue(child.stat().st_mode & 0o200)
            with child.open("r+b") as stream:
                stream.write(b"C")
            self.assertEqual(parent.read_bytes(), b"parent contents")


class DeltaVerificationTests(unittest.TestCase):
    def make_pair(self, root: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
        parent = root / "parent.img"
        output = root / "output.img"
        parent.write_bytes(bytes(range(64)))
        shutil.copyfile(parent, output)
        # Synthetic boot partition occupies [16, 32).
        with output.open("r+b") as stream:
            stream.seek(20)
            stream.write(b"cmdline")
        return parent, output

    def test_accepts_changes_confined_to_boot_partition(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent, output = self.make_pair(pathlib.Path(temporary))

            evidence = CMA.compare_outside_boot(
                parent, output, boot_offset=16, boot_size=16, image_size=64, block_size=7
            )

            self.assertEqual([(item.offset, item.size) for item in evidence], [(0, 16), (32, 32)])
            self.assertTrue(all(item.parent_sha256 == item.output_sha256 for item in evidence))

    def test_detects_mutation_before_or_after_boot_partition(self):
        for offset in (3, 40):
            with self.subTest(offset=offset), tempfile.TemporaryDirectory() as temporary:
                parent, output = self.make_pair(pathlib.Path(temporary))
                with output.open("r+b") as stream:
                    stream.seek(offset)
                    stream.write(b"X")

                with self.assertRaisesRegex(CMA.ExperimentError, "outside boot partition"):
                    CMA.compare_outside_boot(
                        parent,
                        output,
                        boot_offset=16,
                        boot_size=16,
                        image_size=64,
                        block_size=7,
                    )

    def test_requires_only_cmdline_payload_to_change(self):
        before = {"Image": "a", "cmdline.txt": "b", "overlays/x.dtbo": "c"}
        after = {**before, "cmdline.txt": "d"}

        evidence = CMA.compare_payloads(before, after, expected_count=3)

        self.assertEqual(evidence["payload_count"], 3)
        self.assertEqual(evidence["unchanged_payload_count"], 2)
        self.assertEqual(evidence["changed_payloads"], ["cmdline.txt"])

        after["Image"] = "tampered"
        with self.assertRaisesRegex(CMA.ExperimentError, "unexpected changed"):
            CMA.compare_payloads(before, after, expected_count=3)

    def test_detects_payload_name_changes(self):
        before = {"Image": "a", "cmdline.txt": "b"}
        after = {"Image": "a", "renamed.txt": "c"}

        with self.assertRaisesRegex(CMA.ExperimentError, "payload names changed"):
            CMA.compare_payloads(before, after, expected_count=2)


@unittest.skipUnless(shutil.which("mformat") and shutil.which("mcopy"), "mtools not installed")
class MtoolsMutationTests(unittest.TestCase):
    def test_replaces_only_cmdline_in_small_offset_fat_fixture(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            image = root / "fixture.img"
            offset = 1_048_576
            with image.open("wb") as stream:
                stream.truncate(offset + 4 * 1024 * 1024)
            environment = os.environ.copy()
            environment["MTOOLS_SKIP_CHECK"] = "1"
            formatted = subprocess.run(
                ["mformat", "-i", f"{image}@@{offset}", "::"],
                capture_output=True,
                text=True,
                env=environment,
            )
            self.assertEqual(formatted.returncode, 0, formatted.stderr)
            original = root / "original"
            original.mkdir()
            (original / "cmdline.txt").write_bytes(CMA.PRISTINE_CMDLINE)
            (original / "Image").write_bytes(b"kernel")
            for path in (original / "cmdline.txt", original / "Image"):
                copied = subprocess.run(
                    ["mcopy", "-i", f"{image}@@{offset}", str(path), f"::{path.name}"],
                    capture_output=True,
                    text=True,
                    env=environment,
                )
                self.assertEqual(copied.returncode, 0, copied.stderr)

            replacement = root / "replacement.txt"
            replacement.write_bytes(CMA.append_experiment_argument(CMA.PRISTINE_CMDLINE))
            CMA.replace_cmdline(image, replacement, offset, "mcopy")
            extracted = root / "extracted"
            CMA.extract_boot_payloads(image, extracted, offset, "mcopy")

            hashes_before = CMA.payload_hashes(original)
            hashes_after = CMA.payload_hashes(extracted)
            evidence = CMA.compare_payloads(hashes_before, hashes_after, expected_count=2)
            self.assertEqual(evidence["changed_payloads"], ["cmdline.txt"])
            self.assertEqual(
                (extracted / "cmdline.txt").read_bytes(),
                replacement.read_bytes(),
            )


if __name__ == "__main__":
    unittest.main()
