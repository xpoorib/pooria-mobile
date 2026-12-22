"""Artifact-verification tests for verify_apk (APK and AAB layouts).

Regression guard: AAB entries are prefixed with `base/` (base/dex/...,
base/lib/...), which once made verification reject valid bundles.
"""

import tempfile
import unittest
import zipfile
from pathlib import Path

from pooria_mobile.build_android import BuildError, verify_apk


def _zip(path: Path, entries: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for entry in entries:
            zf.writestr(entry, b"x")
    return path


class VerifyApkTests(unittest.TestCase):
    def test_apk_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = _zip(
                Path(tmp) / "app.apk",
                [
                    "classes.dex",
                    "lib/arm64-v8a/libpooria.so",
                    "lib/armeabi-v7a/libpooria.so",
                    "lib/x86_64/libpooria.so",
                    "assets/app.pbc",
                    "AndroidManifest.xml",
                ],
            )
            report = verify_apk(apk)
            self.assertTrue(report["has_arm64_libpooria"])
            self.assertTrue(report["has_app_pbc"])
            self.assertEqual(len(report["libpooria_so"]), 3)

    def test_aab_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            aab = _zip(
                Path(tmp) / "app.aab",
                [
                    "base/dex/classes.dex",
                    "base/lib/arm64-v8a/libpooria.so",
                    "base/assets/app.pbc",
                    "base/manifest/AndroidManifest.xml",
                    "BundleConfig.pb",
                ],
            )
            report = verify_apk(aab)
            self.assertTrue(report["has_arm64_libpooria"])
            self.assertTrue(report["has_manifest"])

    def test_missing_bytecode_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = _zip(
                Path(tmp) / "app.apk",
                ["classes.dex", "lib/arm64-v8a/libpooria.so", "AndroidManifest.xml"],
            )
            with self.assertRaises(BuildError):
                verify_apk(bad)


if __name__ == "__main__":
    unittest.main()
