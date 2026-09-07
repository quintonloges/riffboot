import os
import pathlib
import re
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
PRODUCT = ROOT / "product/riffboot_rpi5_diagnostics.mk"
COLLECTOR = ROOT / "product/diagnostics/riffboot-collect-diagnostics.sh"
INIT = ROOT / "product/diagnostics/riffboot-diagnostics.rc"
COLLECTOR_TEXT = COLLECTOR.read_text(encoding="utf-8")
COLLECTOR_FUNCTIONS = COLLECTOR_TEXT.split("# Main one-shot collection starts here.", 1)[0]


class DiagnosticProductTests(unittest.TestCase):
    def run_function_harness(
        self, temporary_path: pathlib.Path, body: str
    ) -> subprocess.CompletedProcess[str]:
        harness = temporary_path / "harness.sh"
        harness.write_text(
            COLLECTOR_FUNCTIONS
            + "\nPATH=/usr/bin:/bin\nexport PATH\n"
            + body,
            encoding="utf-8",
        )
        environment = os.environ.copy()
        environment["TEST_ROOT"] = str(temporary_path)
        return subprocess.run(
            ["sh", str(harness)],
            cwd=temporary_path,
            env=environment,
            capture_output=True,
            text=True,
        )

    def test_product_is_sd_userdebug_diagnostics_composition(self):
        product = PRODUCT.read_text(encoding="utf-8")
        self.assertIn("device/brcm/rpi5/aosp_rpi5.mk", product)
        self.assertIn("PRODUCT_NAME := riffboot_rpi5_diagnostics", product)
        self.assertIn("PRODUCT_DEVICE := riffboot_rpi5", product)
        self.assertIn("ifeq ($(TARGET_BUILD_VARIANT),userdebug)", product)
        self.assertNotIn("riffboot_common.mk", "\n".join(
            line for line in product.splitlines() if not line.lstrip().startswith("#")
        ))
        self.assertNotIn("RiffBootLauncher", product)
        self.assertNotIn("fstab.rpi5.usb", product)

    def test_init_runs_once_after_data_without_network_changes(self):
        init = INIT.read_text(encoding="utf-8")
        self.assertIn("on post-fs-data && property:ro.debuggable=1", init)
        self.assertIn("oneshot", init)
        self.assertIn("user root", init)
        self.assertIn("seclabel u:r:su:s0", init)
        self.assertNotIn("restart", init)
        self.assertNotRegex(init, r"\b(socket|setprop|tcp|network)\b")

    def test_properties_cover_graphics_loader_and_renderer_selection(self):
        collector = COLLECTOR.read_text(encoding="utf-8")
        for property_name in (
            "ro.hardware.egl",
            "ro.hardware.vulkan",
            "ro.hardware.hwcomposer",
            "ro.egl.apex",
            "drm.gpu.vendor_name",
            "ro.kernel.qemu",
            "debug.renderengine.backend",
            "debug.sf.renderengine.backend",
        ):
            self.assertIn(property_name, collector)

    def test_collector_has_a_hard_aggregate_export_bound(self):
        collector = COLLECTOR.read_text(encoding="utf-8")
        constants = {
            name: int(value)
            for name, value in re.findall(r"^(MAX_[A-Z_]+)=(\d+)$", collector, re.MULTILINE)
        }
        per_sample = sum(
            constants[name]
            for name in (
                "MAX_LOGCAT_BYTES",
                "MAX_DMESG_BYTES",
                "MAX_DRM_BYTES",
                "MAX_PROPERTIES_BYTES",
                "MAX_CMDLINE_BYTES",
                "MAX_MEMINFO_BYTES",
                "MAX_DEFERRED_BYTES",
                "MAX_IOMEM_BYTES",
                "MAX_INTERRUPTS_BYTES",
                "MAX_MODULES_BYTES",
                "MAX_UNAME_BYTES",
            )
        )
        maximum_payload = constants["MAX_FDT_BYTES"] + 2 * per_sample
        self.assertLess(maximum_payload, constants["MAX_EXPORT_BYTES"])
        self.assertIn("MAX_TIMEOUT_BUDGET_SECONDS=227", collector)
        self.assertIn("MAX_EXPORT_BYTES - EXPORT_MARKER_RESERVE_BYTES", collector)

    def test_export_refuses_existing_paths_and_completes_last(self):
        collector = COLLECTOR.read_text(encoding="utf-8")
        self.assertIn("BOOT_MOUNT=${STATE_ROOT}/boot-mount", collector)
        self.assertIn('grep -F -q " ${BOOT_MOUNT} " /proc/mounts', collector)
        self.assertIn("refused_existing_mount", collector)
        self.assertIn("trap abort_export HUP INT TERM", collector)
        signal_handler = collector[
            collector.index("abort_export() {") : collector.index("export_capture() {")
        ]
        self.assertIn("cleanup_mount", signal_handler)
        self.assertIn("trap - EXIT HUP INT TERM", signal_handler)
        self.assertIn("exit 1", signal_handler)
        refusal = collector.index('[ -e "${EXPORT_DIR}" ] || [ -L "${EXPORT_DIR}" ]')
        destination_creation = collector.index('mkdir "${EXPORT_DIR}"')
        checksums = collector.index("status.txt manifest.txt SHA256SUMS")
        complete = collector.index('> "${EXPORT_DIR}/COMPLETE.txt"')
        sync = collector.index("if ! sync;", complete)
        unmount = collector.index('umount "${BOOT_MOUNT}"', sync)
        self.assertLess(refusal, destination_creation)
        self.assertLess(checksums, complete)
        self.assertLess(complete, sync)
        self.assertLess(sync, unmount)
        self.assertNotIn("cp -R", collector)
        self.assertNotIn("config.txt", collector)

    def test_existing_capture_is_a_recorded_one_attempt_refusal(self):
        collector = COLLECTOR.read_text(encoding="utf-8")
        guard = collector[collector.index("# Main one-shot collection starts here.") :]
        self.assertIn('record_export_status status refused_existing_capture', guard)
        self.assertIn('record_export_status status refused_symlink_capture', guard)

    def test_collector_shell_syntax(self):
        result = subprocess.run(
            ["sh", "-n", str(COLLECTOR)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_bounded_command_caps_bytes_and_records_command_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            result = self.run_function_harness(
                temporary_path,
                r'''
CAPTURE_DIR="${TEST_ROOT}/capture"
STATUS_FILE="${CAPTURE_DIR}/status.txt"
mkdir "${CAPTURE_DIR}"
: > "${STATUS_FILE}"
bounded_command "${CAPTURE_DIR}/capped.txt" capped 16 2 \
    sh -c "printf 0123456789abcdefghijklmnopqrstuvwxyz"
bounded_command "${CAPTURE_DIR}/failed.txt" failed 128 2 \
    sh -c "printf command-failed; exit 7"
''',
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((temporary_path / "capture/capped.txt").read_bytes(), b"0123456789abcdef")
            self.assertEqual((temporary_path / "capture/failed.txt").read_bytes(), b"command-failed")
            status = (temporary_path / "capture/status.txt").read_text(encoding="utf-8")
            self.assertIn("capped.bytes=16", status)
            self.assertIn("capped.possibly_truncated=true", status)
            self.assertIn("failed.command_status=7", status)

    def test_binary_capture_remains_binary_and_records_truncation(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            source = temporary_path / "source.dtb"
            source.write_bytes(bytes(range(100)))
            result = self.run_function_harness(
                temporary_path,
                r'''
CAPTURE_DIR="${TEST_ROOT}/capture"
STATUS_FILE="${CAPTURE_DIR}/status.txt"
mkdir "${CAPTURE_DIR}"
: > "${STATUS_FILE}"
bounded_binary_file "${TEST_ROOT}/source.dtb" \
    "${CAPTURE_DIR}/device-tree.dtb" \
    "${CAPTURE_DIR}/device-tree-status.txt" fdt 32
''',
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (temporary_path / "capture/device-tree.dtb").read_bytes(), bytes(range(32))
            )
            binary_status = (temporary_path / "capture/device-tree-status.txt").read_text(
                encoding="utf-8"
            )
            self.assertIn("source_bytes=100", binary_status)
            self.assertIn("captured_bytes=32", binary_status)
            self.assertIn("truncated=true", binary_status)

    def test_checksums_roundtrip_and_refuse_existing_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            result = self.run_function_harness(
                temporary_path,
                r'''
CAPTURE_DIR="${TEST_ROOT}/capture"
mkdir -p "${CAPTURE_DIR}/common" "${CAPTURE_DIR}/immediate" \
    "${CAPTURE_DIR}/after-30-seconds"
printf status > "${CAPTURE_DIR}/common/device-tree-status.txt"
printf immediate > "${CAPTURE_DIR}/immediate/sample.txt"
printf later > "${CAPTURE_DIR}/after-30-seconds/sample.txt"
printf status > "${CAPTURE_DIR}/status.txt"
printf manifest > "${CAPTURE_DIR}/manifest.txt"
make_checksums || exit 10
(cd "${CAPTURE_DIR}" && sha256sum -c SHA256SUMS) || exit 11
before=$(sha256sum "${CAPTURE_DIR}/SHA256SUMS")
if make_checksums; then exit 12; fi
after=$(sha256sum "${CAPTURE_DIR}/SHA256SUMS")
[ "${before}" = "${after}" ] || exit 13
''',
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("OK", result.stdout)

    def test_copy_refuses_existing_file_and_symlink_destinations(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            result = self.run_function_harness(
                temporary_path,
                r'''
CAPTURE_DIR="${TEST_ROOT}/capture"
EXPORT_DIR="${TEST_ROOT}/export"
mkdir "${CAPTURE_DIR}" "${EXPORT_DIR}"
printf first > "${CAPTURE_DIR}/first.txt"
copy_capture_file first.txt || exit 20
if copy_capture_file first.txt; then exit 21; fi
printf second > "${CAPTURE_DIR}/second.txt"
printf protected > "${TEST_ROOT}/protected.txt"
ln -s "${TEST_ROOT}/protected.txt" "${EXPORT_DIR}/second.txt"
if copy_capture_file second.txt; then exit 22; fi
[ "$(cat "${TEST_ROOT}/protected.txt")" = protected ] || exit 23
''',
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((temporary_path / "export/first.txt").read_text(), "first")
            self.assertEqual((temporary_path / "protected.txt").read_text(), "protected")

    def test_export_signal_handler_records_interruption_and_exits(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = pathlib.Path(temporary)
            result = self.run_function_harness(
                temporary_path,
                r'''
STATE_ROOT="${TEST_ROOT}/state"
EXPORT_STATUS="${STATE_ROOT}/export-status.txt"
mkdir "${STATE_ROOT}"
mounted=0
trap cleanup_mount EXIT
trap abort_export HUP INT TERM
kill -TERM "$$"
printf resumed > "${TEST_ROOT}/resumed"
''',
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((temporary_path / "resumed").exists())
            self.assertIn(
                "status=interrupted",
                (temporary_path / "state/export-status.txt").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
