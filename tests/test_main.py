"""Verify the real Maa pipeline dispatch without accessing ADB or cart data."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from maa.controller import ReplayController

from src.device import ROOT, Stopped
from src.main import main, select_device


class CommandTest(unittest.TestCase):
    def test_requires_an_authorized_unambiguous_device(self):
        adb = Mock(
            stdout="List of devices attached\nalpha\tdevice\nbeta\tunauthorized\n"
        )
        with (
            patch("src.main.adb_executable", return_value="adb"),
            patch("src.main.adb_output", return_value=adb.stdout),
        ):
            self.assertEqual(select_device("alpha"), ("adb", "alpha"))
            for serial in (None, "beta", "missing"):
                with self.assertRaises(Stopped):
                    select_device(serial)

    def test_default_order_and_task_override(self):
        # DirectHit still requests one frame per task. Repeat the sample frame.
        fixture = ROOT / "tests/fixtures"
        recording = (fixture / "recordings/hello.jsonl").read_text().splitlines()
        calls = Mock()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "resource").symlink_to(ROOT / "resource")
            replay = root / "tasks.jsonl"
            frame = json.loads(recording[1])
            frame["path"] = str(fixture / "screenshots/hello_screen.png")
            replay.write_text(
                recording[0]
                + "\n"
                + "".join(
                    json.dumps({**frame, "timestamp": i}) + "\n" for i in range(1, 4)
                )
            )
            with (
                patch("src.main.ROOT", root),
                patch("sys.argv", ["run", "--max-tasks", "2"]),
                patch("src.main.select_device", return_value=("adb", "offline")),
                patch("src.main.AdbController", return_value=ReplayController(replay)),
                patch("src.actions.Device", return_value="test"),
                patch("src.actions.scan_cart", calls.cart),
                patch("src.coins.collect_coins", calls.coins),
            ):
                self.assertEqual(main(), 0)
        self.assertEqual(
            calls.mock_calls,
            [
                call.cart("test", max_pages=30),
                call.coins("test", tasks=False),
                call.coins("test", tasks=True, max_tasks=2),
            ],
        )
