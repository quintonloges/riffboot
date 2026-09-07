import importlib.util
import pathlib
import sys
import unittest


SCRIPT = pathlib.Path(__file__).parents[1] / "scripts" / "check-apk.py"
SPEC = importlib.util.spec_from_file_location("check_apk", SCRIPT)
check_apk = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = check_apk
SPEC.loader.exec_module(check_apk)


class ParseBadgingTests(unittest.TestCase):
    def test_parses_identity_sdk_and_abis(self):
        info = check_apk.parse_badging(
            "\n".join(
                [
                    "package: name='com.srylain.CloneHero' versionCode='6142' versionName='1.1.0'",
                    "sdkVersion:'26'",
                    "targetSdkVersion:'35'",
                    "native-code: 'arm64-v8a' 'x86_64'",
                ]
            )
        )
        self.assertEqual(info.package, "com.srylain.CloneHero")
        self.assertEqual(info.version_code, "6142")
        self.assertEqual(info.version_name, "1.1.0")
        self.assertEqual(info.min_sdk, 26)
        self.assertEqual(info.target_sdk, 35)
        self.assertEqual(info.native_abis, ("arm64-v8a", "x86_64"))

    def test_validation_rejects_wrong_package_and_missing_arm64(self):
        info = check_apk.ApkInfo("example.fake", "7", "7", 28, 35, ("x86_64",))
        errors = check_apk.validate(
            info, "com.srylain.CloneHero", "arm64-v8a", 28
        )
        self.assertEqual(len(errors), 2)
        self.assertIn("expected", errors[0])
        self.assertIn("arm64-v8a", errors[1])

    def test_validation_enforces_requested_target_sdk_floor(self):
        info = check_apk.ApkInfo(
            "com.srylain.CloneHero", "7", "7", 21, 27, ("arm64-v8a",)
        )
        self.assertEqual(len(check_apk.validate(info, info.package, "arm64-v8a", 28)), 1)

    def test_parses_newer_aapt2_min_sdk_spelling(self):
        info = check_apk.parse_badging("minSdkVersion:'28'\ntargetSdkVersion:'37'")
        self.assertEqual(info.min_sdk, 28)


if __name__ == "__main__":
    unittest.main()
