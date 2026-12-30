"""ADB client selection and process-local GUI environment, with no phone."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.adb import ROOT, adb_executable, adb_output, bundled_adb, configure_path
from src.device import Stopped
from src.main import select_device


class AdbTest(unittest.TestCase):
    def test_clients_are_bundled_for_both_platforms(self):
        linux = bundled_adb(ROOT, "linux", "x86_64")
        windows = bundled_adb(ROOT, "win32", "AMD64")
        with linux.open("rb") as stream:
            self.assertEqual(stream.read(4), b"\x7fELF")
        for name in ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll"):
            with windows.with_name(name).open("rb") as stream:
                self.assertEqual(stream.read(2), b"MZ")
        self.assertIsNone(bundled_adb(ROOT, "linux", "aarch64"))
        self.assertIsNone(bundled_adb(ROOT, "darwin", "x86_64"))

    def test_client_wins_over_path_and_is_visible_to_mxu(self):
        with tempfile.TemporaryDirectory(prefix="内置 工具 ") as tmp:
            fake = Path(tmp) / "adb"
            fake.touch(mode=0o755)
            with (
                patch("src.adb.bundled_adb", return_value=fake),
                patch("src.adb.shutil.which", return_value="other") as search,
                patch.dict(os.environ, {"PATH": "external"}),
                patch(
                    "src.main.adb_output",
                    return_value="List of devices attached\r\nphone\tdevice\r\n",
                ) as output,
            ):
                self.assertEqual(configure_path(), str(fake))
                self.assertEqual(os.environ["PATH"], tmp + os.pathsep + "external")
                self.assertEqual(select_device(None), (str(fake), "phone"))
                output.assert_called_once_with([str(fake), "devices"], timeout=15)
                search.assert_not_called()

    def test_optional_system_fallback_and_missing_client(self):
        with (
            patch("src.adb.bundled_adb", return_value=None),
            patch("src.adb.shutil.which", side_effect=["external", None]),
        ):
            self.assertEqual(adb_executable(), "external")
            with self.assertRaisesRegex(RuntimeError, "ADB"):
                adb_executable()

    def test_failed_adb_returns_diagnostics(self):
        with patch(
            "src.adb.subprocess.run",
            return_value=Mock(returncode=1, stderr="device offline"),
        ):
            with self.assertRaisesRegex(RuntimeError, "device offline"):
                adb_output(["adb", "devices"], timeout=5)

    def test_usb_permissions_are_distinct_from_phone_authorization(self):
        with (
            patch("src.main.adb_executable", return_value="adb"),
            patch(
                "src.main.adb_output",
                return_value="List of devices attached\nphone\tno permissions (udev rules)\n",
            ),
            self.assertRaisesRegex(Stopped, "udev"),
        ):
            select_device(None)

    def test_real_launcher_without_system_adb(self):
        path = bundled_adb()
        if path is None:
            self.skipTest("No bundled client for this host")
        with tempfile.TemporaryDirectory() as other:
            env = {**os.environ, "PATH": other, "PYTHONPATH": str(ROOT)}
            result = subprocess.run(
                [sys.executable, "-m", "src", "adb", "version"],
                cwd=other,
                env=env,
                capture_output=True,
                timeout=30,
                check=True,
            )
            self.assertIn(b"Android Debug Bridge", result.stdout)
            self.assertIn(b"37.0.3", result.stdout)
            self.assertIn(b"vendor", result.stdout)
