import contextlib
import gzip
import hashlib
import importlib.util
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = pathlib.Path(__file__).parents[1] / "scripts" / "check-controller-support.py"
SPEC = importlib.util.spec_from_file_location("check_controller_support", SCRIPT)
controller = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = controller
SPEC.loader.exec_module(controller)


VERSION = "6.18.26-test-v8"
USB_TABLE_OFFSET = 4096
CONFIG = (
    "# synthetic controller support fixture\n"
    + "\n".join(f"{option}=y" for option in controller.REQUIRED_CONFIG)
    + "\n"
).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make_kernel(config=CONFIG, *, omit_name=None, omit_usb=None, tail=b""):
    size = 8192
    image = bytearray(size)
    image[controller.ARM64_MAGIC_OFFSET : controller.ARM64_MAGIC_OFFSET + 4] = (
        controller.ARM64_MAGIC.to_bytes(4, "little")
    )
    banner = f"Linux version {VERSION} (fixture@host) #1 SMP\n\0".encode()
    image[128 : 128 + len(banner)] = banner
    compressed_config = gzip.compress(config, mtime=0)
    ikconfig = controller.IKCFG_START + compressed_config + controller.IKCFG_END
    image[1024 : 1024 + len(ikconfig)] = ikconfig

    name_offset = 2048
    for _, _, name in controller.XPAD_DEVICES:
        if name == omit_name:
            continue
        encoded = name.encode() + b"\0"
        image[name_offset : name_offset + len(encoded)] = encoded
        name_offset += 256

    records = [
        (0x0351, 1),
        (0x0351, 129),
        (0x045E, 1),
        (0x045E, 129),
        (0x3651, 1),
        (0x3651, 129),
        (0x1430, 1),
        (0x1430, 129),
    ]
    record_offset = USB_TABLE_OFFSET
    for identity in records:
        if identity != omit_usb:
            record = controller._usb_id_record(*identity)
            image[record_offset : record_offset + len(record)] = record
        record_offset += 32
    if tail:
        image[-len(tail) :] = tail
    return bytes(image)


def generic_keylayout(axes=None):
    lines = [f"key {code} {name}" for code, name in controller.EXPECTED_KEYS.items()]
    axes = controller.EXPECTED_AXES if axes is None else axes
    lines += [f"axis 0x{code:02x} {name}" for code, name in axes.items()]
    return "\n".join(lines) + "\n"


def xpad_source(*, include_alias=True):
    lines = [
        f'{{ 0x{vendor:04x}, 0x{product:04x}, "{name}", 0, XTYPE_XBOX360 }},'
        for vendor, product, name in controller.XPAD_DEVICES
    ]
    if include_alias:
        lines.extend(
            [
                "XPAD_XBOX360_VENDOR(0x0351),",
                "XPAD_XBOX360_VENDOR(0x3651),",
                "XPAD_XBOX360_VENDOR(0x1430),",
            ]
        )
    return "\n".join(lines) + "\n"


BUILD_SOURCE = """kernel_build(
    name = "rpi5",
    defconfig = "arch/arm64/configs/android_rpi5_defconfig",
    make_goals = ["Image", "modules", "dtbs"],
)
"""


def source_lock(image, sources):
    return {
        "schema_version": 1,
        "prebuilt_project": "device/brcm/rpi5-kernel",
        "prebuilt_revision": "a" * 40,
        "image_sha256": digest(image),
        "version": VERSION,
        "source_revision": "b" * 40,
        "source_files": {path: digest(data) for path, data in sources.items()},
        "build_target": "//common:rpi5",
        "defconfig": "arch/arm64/configs/android_rpi5_defconfig",
    }


def pins_for(lock):
    return {
        "raspberry_vanilla": {
            "projects": [
                {
                    "path": lock["prebuilt_project"],
                    "revision": lock["prebuilt_revision"],
                }
            ]
        }
    }


class KernelVerificationTests(unittest.TestCase):
    def test_synthetic_supported_kernel_passes(self):
        image = make_kernel()
        evidence = controller.verify_kernel_image_bytes(image, digest(image), VERSION)

        self.assertTrue(evidence["arm64_magic"])
        self.assertTrue(evidence["xpad_built_in"])
        self.assertEqual(evidence["embedded_config_sha256"], digest(CONFIG))
        self.assertEqual(
            evidence["xpad_usb_interface_offsets"]["0351:protocol-1"],
            USB_TABLE_OFFSET,
        )
        self.assertIn("CRKD LP Black Tribal Edition (Xbox) ", evidence["crkd_device_name_offsets"])

    def test_missing_controller_support_is_rejected(self):
        name = controller.CRKD_DEVICES[1][2]
        missing_name = make_kernel(omit_name=name)
        with self.assertRaisesRegex(controller.VerificationError, "Black Tribal.*found 0"):
            controller.verify_kernel_image_bytes(missing_name, digest(missing_name), VERSION)

        missing_wireless = make_kernel(omit_usb=(0x3651, 129))
        with self.assertRaisesRegex(controller.VerificationError, "0x3651, protocol 129.*found 0"):
            controller.verify_kernel_image_bytes(
                missing_wireless, digest(missing_wireless), VERSION
            )

    def test_xpad_as_module_is_rejected(self):
        module_config = CONFIG.replace(b"CONFIG_JOYSTICK_XPAD=y", b"CONFIG_JOYSTICK_XPAD=m")
        image = make_kernel(module_config)
        with self.assertRaisesRegex(controller.VerificationError, "CONFIG_JOYSTICK_XPAD is m"):
            controller.verify_kernel_image_bytes(image, digest(image), VERSION)

    def test_pc_mode_eight_xplorer_identity_and_usb_match_are_required(self):
        for image in (make_kernel(omit_name=controller.XPLORER_DEVICE[2]),
                      make_kernel(omit_usb=(0x1430, 1))):
            with self.assertRaisesRegex(controller.VerificationError, "X-plorer|0x1430"):
                controller.verify_kernel_image_bytes(image, digest(image), VERSION)

    def test_arm64_magic_and_hash_are_locked(self):
        image = make_kernel()
        with self.assertRaisesRegex(controller.VerificationError, "SHA-256"):
            controller.verify_kernel_image_bytes(image, "0" * 64, VERSION)
        damaged = bytearray(image)
        damaged[controller.ARM64_MAGIC_OFFSET] ^= 0xFF
        damaged = bytes(damaged)
        with self.assertRaisesRegex(controller.VerificationError, "ARM64 magic"):
            controller.verify_kernel_image_bytes(damaged, digest(damaged), VERSION)

    def test_embedded_config_requires_bounded_gzip_and_end_marker(self):
        malformed = controller.IKCFG_START + b"not-gzip" + controller.IKCFG_END
        with self.assertRaisesRegex(controller.VerificationError, "not followed by a gzip"):
            controller.extract_embedded_config(malformed)

        oversized = b"A" * (controller.MAX_CONFIG_SIZE + 1)
        bomb = controller.IKCFG_START + gzip.compress(oversized, mtime=0) + controller.IKCFG_END
        with self.assertRaisesRegex(controller.VerificationError, "exceeds"):
            controller.extract_embedded_config(bomb)

        missing_end = controller.IKCFG_START + gzip.compress(CONFIG, mtime=0) + b"WRONG_END"
        with self.assertRaisesRegex(controller.VerificationError, "IKCFG_ED"):
            controller.extract_embedded_config(missing_end)


class SourceVerificationTests(unittest.TestCase):
    def _write_sources(self, root, sources):
        for relative, data in sources.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def test_exact_source_subset_and_build_route_pass(self):
        sources = {
            "drivers/input/joystick/xpad.c": xpad_source().encode(),
            "arch/arm64/configs/android_rpi5_defconfig": CONFIG,
            "BUILD.bazel": BUILD_SOURCE.encode(),
        }
        image = make_kernel()
        lock = source_lock(image, sources)
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            self._write_sources(root, sources)
            evidence = controller.verify_source_tree(root, lock, CONFIG)

        self.assertTrue(evidence["verified"])
        self.assertEqual(evidence["build_target"], "//common:rpi5")
        self.assertEqual(evidence["xpad_vendor_aliases"], ["0x0351", "0x3651", "0x1430"])
        self.assertEqual(evidence["xplorer_device"]["product"], "0x4748")

    def test_missing_vendor_alias_fails_after_hashes_match(self):
        sources = {
            "drivers/input/joystick/xpad.c": xpad_source(include_alias=False).encode(),
            "arch/arm64/configs/android_rpi5_defconfig": CONFIG,
            "BUILD.bazel": BUILD_SOURCE.encode(),
        }
        lock = source_lock(make_kernel(), sources)
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            self._write_sources(root, sources)
            with self.assertRaisesRegex(controller.VerificationError, "XPAD_XBOX360_VENDOR"):
                controller.verify_source_tree(root, lock, CONFIG)

    def test_source_hash_and_embedded_defconfig_mismatch_fail(self):
        sources = {
            "drivers/input/joystick/xpad.c": xpad_source().encode(),
            "arch/arm64/configs/android_rpi5_defconfig": CONFIG,
            "BUILD.bazel": BUILD_SOURCE.encode(),
        }
        lock = source_lock(make_kernel(), sources)
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            self._write_sources(root, sources)
            xpad = root / "drivers/input/joystick/xpad.c"
            xpad.write_bytes(xpad.read_bytes() + b"// drift\n")
            with self.assertRaisesRegex(controller.VerificationError, "xpad.c SHA-256"):
                controller.verify_source_tree(root, lock, CONFIG)

        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            self._write_sources(root, sources)
            with self.assertRaisesRegex(controller.VerificationError, "does not exactly match"):
                controller.verify_source_tree(root, lock, CONFIG + b"CONFIG_EXTRA=y\n")


class KeylayoutTests(unittest.TestCase):
    def test_xplorer_requires_its_standard_buttons_and_axis_semantics(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "Vendor_1430_Product_4748.kl"
            original = generic_keylayout(controller.XPLORER_AXES)
            path.write_text(original, encoding="utf-8")
            result = controller.verify_xplorer_keylayout(path)
            self.assertEqual(result["keys_verified"]["304"], "BUTTON_A")
            self.assertEqual(result["axes_verified"]["0x03"], "Z")
            for text, error in ((original.replace("key 304 BUTTON_A", "key 304 BUTTON_B"), "key 304"),
                                (generic_keylayout(), "axis 0x02")):
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(controller.VerificationError, error):
                    controller.verify_xplorer_keylayout(path)

    def test_missing_xplorer_layout_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "missing.kl"
            with self.assertRaisesRegex(controller.VerificationError, "X-plorer keylayout"):
                controller.verify_xplorer_keylayout(path)

    def test_generic_mapping_passes_and_drift_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "Generic.kl"
            path.write_text(generic_keylayout(), encoding="utf-8")
            evidence = controller.verify_generic_keylayout(path)
            self.assertEqual(evidence["keys_verified"]["304"], "BUTTON_A")

            path.write_text(
                generic_keylayout().replace("key 304 BUTTON_A", "key 304 BUTTON_B"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(controller.VerificationError, "key 304"):
                controller.verify_generic_keylayout(path)

    def test_crkd_specific_keylayout_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            path = root / "Generic.kl"
            path.write_text(generic_keylayout(), encoding="utf-8")
            (root / "Vendor_0351_Product_1000.kl").write_text("key 304 BUTTON_B\n")
            with self.assertRaisesRegex(controller.VerificationError, "CRKD-specific"):
                controller.verify_generic_keylayout(path)


class WorkflowTests(unittest.TestCase):
    def test_omitted_optional_evidence_is_explicitly_unverified(self):
        image = make_kernel()
        sources = {
            "drivers/input/joystick/xpad.c": xpad_source().encode(),
            "arch/arm64/configs/android_rpi5_defconfig": CONFIG,
            "BUILD.bazel": BUILD_SOURCE.encode(),
        }
        lock = source_lock(image, sources)
        with tempfile.TemporaryDirectory() as temporary:
            workspace = pathlib.Path(temporary)
            kernel_path = workspace / lock["prebuilt_project"] / "Image"
            kernel_path.parent.mkdir(parents=True)
            kernel_path.write_bytes(image)
            keylayout = workspace / "device/brcm/rpi5/keylayout/Generic.kl"
            keylayout.parent.mkdir(parents=True)
            keylayout.write_text(generic_keylayout(), encoding="utf-8")
            xplorer = workspace / controller.XPLORER_KEYLAYOUT
            xplorer.parent.mkdir(parents=True)
            xplorer.write_text(generic_keylayout(controller.XPLORER_AXES), encoding="utf-8")
            evidence = controller.verify_controller_support(
                workspace, kernel_lock=lock, pins=pins_for(lock)
            )

        self.assertFalse(evidence["source_verification"]["performed"])
        self.assertFalse(evidence["source_verification"]["verified"])
        self.assertIsNone(evidence["boot_kernel_sha256"])
        self.assertFalse(evidence["hardware_validation"])

    def test_pin_mismatch_and_require_cma_without_boot_fail(self):
        image = make_kernel()
        sources = {
            "drivers/input/joystick/xpad.c": xpad_source().encode(),
            "arch/arm64/configs/android_rpi5_defconfig": CONFIG,
            "BUILD.bazel": BUILD_SOURCE.encode(),
        }
        lock = source_lock(image, sources)
        bad_pins = pins_for(lock)
        bad_pins["raspberry_vanilla"]["projects"][0]["revision"] = "c" * 40
        with self.assertRaisesRegex(controller.VerificationError, "does not match pins"):
            controller.validate_lock_against_pins(lock, bad_pins)
        with self.assertRaisesRegex(controller.VerificationError, "requires --boot-image"):
            controller.verify_controller_support(
                pathlib.Path("unused"), require_cma=True, kernel_lock=lock, pins=pins_for(lock)
            )

    def test_json_failure_is_machine_readable(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = controller.main(["--require-cma", "--json"])
        self.assertEqual(result, 1)
        self.assertIn('"valid": false', output.getvalue())
        self.assertIn("--require-cma requires --boot-image", output.getvalue())


@unittest.skipUnless(shutil.which("mformat") and shutil.which("mcopy"), "mtools not installed")
class MtoolsBootPartitionTests(unittest.TestCase):
    def _copy(self, source, fat, name, overwrite=False):
        command = ["mcopy"]
        if overwrite:
            command.append("-o")
        command.extend(["-i", str(fat), str(source), f"::{name}"])
        environment = os.environ.copy()
        environment["MTOOLS_SKIP_CHECK"] = "1"
        result = subprocess.run(command, capture_output=True, text=True, env=environment)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_extracts_checked_kernel_and_rejects_stale_boot_and_cmdline_drift(self):
        image = make_kernel()
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            fat = root / "boot.fat"
            with fat.open("wb") as stream:
                stream.truncate(40 * 1024 * 1024)
            environment = os.environ.copy()
            environment["MTOOLS_SKIP_CHECK"] = "1"
            formatted = subprocess.run(
                ["mformat", "-i", str(fat), "::"],
                capture_output=True,
                text=True,
                env=environment,
            )
            self.assertEqual(formatted.returncode, 0, formatted.stderr)

            kernel_file = root / "Image"
            kernel_file.write_bytes(image)
            cmdline_file = root / "cmdline.txt"
            cmdline_file.write_text(
                f"console=tty1 {controller.REQUIRED_CMA_ARGUMENT}\n", encoding="utf-8"
            )
            self._copy(kernel_file, fat, "Image")
            self._copy(cmdline_file, fat, "cmdline.txt")

            fat_hash_before = controller.sha256_file(fat)
            evidence = controller.verify_boot_partition(
                fat, digest(image), require_cma=True, mcopy="mcopy"
            )
            self.assertEqual(evidence["kernel_sha256"], digest(image))
            self.assertEqual(evidence["boot_partition_sha256"], fat_hash_before)
            self.assertEqual(controller.sha256_file(fat), fat_hash_before)

            stale = make_kernel(tail=b"stale")
            kernel_file.write_bytes(stale)
            self._copy(kernel_file, fat, "Image", overwrite=True)
            with self.assertRaisesRegex(controller.VerificationError, "checked prebuilt"):
                controller.verify_boot_partition(
                    fat, digest(image), require_cma=True, mcopy="mcopy"
                )

            kernel_file.write_bytes(image)
            self._copy(kernel_file, fat, "Image", overwrite=True)
            cmdline_file.write_text("console=tty1\n", encoding="utf-8")
            self._copy(cmdline_file, fat, "cmdline.txt", overwrite=True)
            with self.assertRaisesRegex(controller.VerificationError, "expected exactly cma"):
                controller.verify_boot_partition(
                    fat, digest(image), require_cma=True, mcopy="mcopy"
                )

            cmdline_file.write_text(
                f"{controller.REQUIRED_CMA_ARGUMENT} xpad.dpad_to_buttons=1\n",
                encoding="utf-8",
            )
            self._copy(cmdline_file, fat, "cmdline.txt", overwrite=True)
            with self.assertRaisesRegex(controller.VerificationError, "xpad behavioral overrides"):
                controller.verify_boot_partition(
                    fat, digest(image), require_cma=True, mcopy="mcopy"
                )


if __name__ == "__main__":
    unittest.main()
