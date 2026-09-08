"""Exercise the contributor command interface without downloading or building AOSP."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent


def script(name, *args):
    return subprocess.run([str(ROOT / "scripts" / name), *args], cwd=ROOT,
                          capture_output=True, text=True, check=False)


class BuildSelectionTests(unittest.TestCase):
    def test_default_is_usb_user_product(self):
        result = script("build.sh", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lunch riffboot_rpi5-cp2a-user\n", result.stdout)
        self.assertIn("DISABLE_AUTO_INSTALLCLEAN=true m -j", result.stdout)
        self.assertIn("bootimage systemimage vendorimage", result.stdout)
        self.assertIn("rpi5-mkimg.sh", result.stdout)

    def test_sd_and_partition_only_are_explicit(self):
        result = script("build.sh", "--dry-run", "--boot-media", "sd", "--skip-image")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lunch riffboot_rpi5_sd-cp2a-user\n", result.stdout)
        self.assertNotIn("rpi5-mkimg.sh", result.stdout)

    def test_compatibility_gate_is_upstream_sd(self):
        result = script("build.sh", "--dry-run", "--compatibility")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lunch aosp_rpi5-cp2a-userdebug\n", result.stdout)

    def test_diagnostics_selects_separate_sd_userdebug_artifact(self):
        result = script("build.sh", "--dry-run", "--diagnostics", "--jobs", "4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lunch riffboot_rpi5_diagnostics-cp2a-userdebug\n", result.stdout)
        self.assertIn("m -j4 bootimage systemimage vendorimage", result.stdout)
        self.assertIn("--artifact-name riffboot-diagnostics-rpi5", result.stdout)
        self.assertIn("--variant userdebug --boot-media sd", result.stdout)

    def test_diagnostics_rejects_release_usb_or_untouched_gate_flags(self):
        for option in [("--boot-media", "usb"), ("--variant", "user"), ("--compatibility",)]:
            for args in [("--diagnostics", *option), (*option, "--diagnostics")]:
                with self.subTest(args=args):
                    self.assertNotEqual(script("build.sh", "--dry-run", *args).returncode, 0)

    def test_invalid_choices_fail_before_work(self):
        for args in [("--jobs", "0"), ("--jobs", "2;false"), ("--boot-media", "nvme"),
                     ("--variant", "eng"), ("--workspace",)]:
            with self.subTest(args=args):
                self.assertNotEqual(script("build.sh", "--dry-run", *args).returncode, 0)

    def test_boot_repack_is_explicit_and_skips_android_build_and_disk_assembly(self):
        result = script("build.sh", "--dry-run", "--diagnostics",
                        "--repack-boot", "/tmp/existing-ramdisk.img",
                        "--ramdisk-sha256", "a" * 64,
                        "--boot-output-dir", "/tmp/new-boot-artifacts")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rebuild-boot.py", result.stdout)
        self.assertIn("--product riffboot_rpi5_diagnostics", result.stdout)
        self.assertNotIn("lunch ", result.stdout)
        self.assertNotIn("systemimage", result.stdout)
        self.assertNotIn("rpi5-mkimg.sh", result.stdout)

    def test_boot_repack_rejects_missing_or_conflicting_options(self):
        for args in [("--repack-boot",), ("--repack-boot", "/tmp/ramdisk.img"),
                     ("--boot-output-dir", "/tmp/output"),
                     ("--repack-boot", "/tmp/ramdisk.img", "--boot-output-dir",
                      "/tmp/output", "--ramdisk-sha256", "a" * 64, "--no-image"),
                     ("--repack-boot", "/tmp/ramdisk.img", "--boot-output-dir", "/tmp/output"),
                     ("--ramdisk-sha256", "a" * 64)]:
            with self.subTest(args=args):
                self.assertNotEqual(script("build.sh", "--dry-run", *args).returncode, 0)

    def test_boot_repack_preflight_rejects_unverified_ramdisk_and_existing_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            ramdisk = directory / "ramdisk.img"
            ramdisk.write_bytes(b"a ramdisk from another build")
            output = directory / "output"
            args = ("--check", "--repack-boot", str(ramdisk),
                    "--ramdisk-sha256", "0" * 64, "--boot-output-dir", str(output))
            result = script("build.sh", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("ramdisk SHA-256 mismatch", result.stderr)
            self.assertFalse(output.exists())
            output.mkdir()
            marker = output / "preserve.txt"
            marker.write_text("existing artifact")
            result = script("build.sh", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("output directory already exists", result.stderr)
            self.assertEqual(marker.read_text(), "existing artifact")

    def test_compatibility_rejects_contradictory_flags_in_either_order(self):
        for option in [("--boot-media", "usb"), ("--variant", "user")]:
            for args in [("--compatibility", *option), (*option, "--compatibility")]:
                with self.subTest(args=args):
                    self.assertNotEqual(script("build.sh", "--dry-run", *args).returncode, 0)

    def test_bootstrap_rejects_workspace_containing_source(self):
        for workspace in [ROOT, ROOT.parent]:
            result = script("bootstrap.sh", "--dry-run", "--workspace", str(workspace))
            self.assertNotEqual(result.returncode, 0)

    def test_bootstrap_dry_run_has_no_side_effects(self):
        with tempfile.TemporaryDirectory(prefix="riffboot test ") as temporary:
            workspace = Path(temporary) / "new workspace"
            result = script("bootstrap.sh", "--dry-run", "--no-sync", "--workspace", str(workspace))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(workspace.exists())
            self.assertNotIn("repo sync", result.stdout)
            pins = json.loads((ROOT / "manifest/pins.json").read_text())
            self.assertIn(pins["aosp"]["manifest_revision"], result.stdout)


class ManifestValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("update_upstream", ROOT / "scripts/update-upstream.py")
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_committed_manifest_and_pins_agree(self):
        self.module.validate_local(self.module.load_pins())

    def test_moving_revision_and_xml_drift_are_rejected(self):
        for revision in ["android-17.0", "0" * 40]:
            pins = self.module.load_pins()
            pins["raspberry_vanilla"]["projects"][0]["revision"] = revision
            with self.subTest(revision=revision), self.assertRaises(self.module.PinError):
                self.module.validate_local(pins)

    def test_duplicate_paths_are_rejected(self):
        pins = self.module.load_pins()
        projects = pins["raspberry_vanilla"]["projects"]
        projects[1]["path"] = projects[0]["path"]
        with self.assertRaises(self.module.PinError):
            self.module.validate_local(pins)

    def test_xml_documents_parse_and_no_pi4_target_is_added(self):
        for area in ["apps", "manifest", "product", "overlays"]:
            for path in (ROOT / area).rglob("*.xml"):
                with self.subTest(path=path):
                    ET.parse(path)
        pins = self.module.load_pins()
        self.assertFalse(any("rpi4" in p["path"] for p in pins["raspberry_vanilla"]["projects"]))


if __name__ == "__main__":
    unittest.main()
