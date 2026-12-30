#!/usr/bin/env python3
"""Offline tests for tools/extract_cart_items.py.

The extractor never touches a device: it only reshapes MaaFramework log lines,
so a synthetic log is enough to pin the contract down.

Run with::

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "tools" / "extract_cart_items.py"


def load_module():
    spec = importlib.util.spec_from_file_location("extract_cart_items", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reco_line(name: str, reco_id: int, entries: list[tuple[str, list[int]]]) -> str:
    """Build one MaaFramework ``reco [result=...]`` log line."""
    all_results = [
        {"box": box, "score": 0.99, "text": text} for text, box in entries
    ]
    detail = {"all": all_results, "filtered": all_results, "best": None}
    payload = {
        "algorithm": "OCR",
        "box": [0, 0, 720, 1100],
        "detail": detail,
        "name": name,
        "reco_id": reco_id,
    }
    return (
        "[2026-09-11 15:00:00.000][INF][Px1][Tx1][Recognizer.cpp][L103]"
        f" reco [result={json.dumps(payload, ensure_ascii=False)}] \n"
    )


def reco_miss_line(name: str, reco_id: int) -> str:
    """A MaaFramework ``reco`` line for a recognition that did not hit."""
    payload = {
        "algorithm": "OCR",
        "box": None,
        "detail": {"all": [], "filtered": [], "best": None},
        "name": name,
        "reco_id": reco_id,
    }
    return (
        "[2026-09-11 15:00:00.000][INF][Px1][Tx1][Recognizer.cpp][L103]"
        f" reco [result={json.dumps(payload, ensure_ascii=False)}] \n"
    )


PAGE_ONE = [
    ("精选旗舰店", [240, 300, 300, 40]),
    ("纯棉短袖T恤男夏季新款", [240, 360, 380, 60]),
    ("¥39.90", [600, 460, 100, 40]),
]
PAGE_TWO = [
    ("数码专营店", [240, 300, 300, 40]),
    ("无线蓝牙耳机半入耳式", [240, 360, 380, 60]),
    ("¥129.00", [600, 460, 100, 40]),
    # Taobao shows no end-of-cart text: the recommendation grid starts and its
    # left card renders its price in the far-left strip (x < 120).
    ("玄武1050", [140, 800, 200, 50]),
    ("¥599", [27, 900, 91, 34]),
    ("利利仪器", [380, 800, 200, 50]),
    ("¥399", [390, 900, 91, 34]),
]


class ExtractCartItemsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_module()
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.log = root / "maafw.log"
        self.output = root / "data" / "cart_items.json"
        self.debug = root / "debug" / "cart_scan_debug.json"
        self.state = root / "data" / ".cart_scan_state.json"
        self.history = root / "data" / "price_history.jsonl"
        self.screencap = root / "debug" / "screencap"
        self.screencap.mkdir(parents=True)
        self.log.write_text(
            "[2026-09-11 14:59:00.000][INF][Px1][Tx1][Recognizer.cpp][L103]"
            ' reco [result={"algorithm":"DirectHit","detail":null,'
            '"name":"CartRecognition","reco_id":1}] \n',
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def invoke(self, *extra: str) -> None:
        argv = [
            "extract_cart_items.py",
            "--log",
            str(self.log),
            "--output",
            str(self.output),
            "--debug",
            str(self.debug),
            "--state",
            str(self.state),
            "--history",
            str(self.history),
            "--screencap-dir",
            str(self.screencap),
            "--max-pages",
            "15",
            *extra,
        ]
        original = self.module.sys.argv
        self.module.sys.argv = argv
        try:
            code = self.module.main()
        finally:
            self.module.sys.argv = original
        self.assertEqual(code, 0)

    def read_output(self) -> dict:
        return json.loads(self.output.read_text(encoding="utf-8"))

    def read_debug(self) -> dict:
        return json.loads(self.debug.read_text(encoding="utf-8"))

    def test_full_scan_contract(self) -> None:
        self.invoke("--clear")
        cleared = self.read_output()
        self.assertEqual(cleared["scan_status"], "running")
        self.assertEqual(cleared["items"], [])
        self.assertGreater(self.state.stat().st_size, 0)

        # Page 1 is recognised right after the clear.
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(reco_line("CartLoopOCR", 10, PAGE_ONE))
        self.invoke()
        running = self.read_output()
        self.assertEqual(running["scan_status"], "running")
        self.assertEqual(running["item_count"], 1)
        self.assertEqual(running["items"][0]["product_name"], "纯棉短袖T恤男夏季新款")
        self.assertEqual(running["items"][0]["price"], 39.9)
        self.assertEqual(running["items"][0]["shop_name"], "精选旗舰店")

        # Page 2 reaches the recommendation grid, so its feed rows are dropped.
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(reco_line("CartLoopOCR", 11, PAGE_TWO))
        screenshot = self.screencap / "20260911_150000_CartLoopShoot.jpg"
        screenshot.write_bytes(b"\xff\xd8\xff\xd9")
        time.sleep(0.01)
        self.invoke("--finalize")

        final = self.read_output()
        self.assertEqual(final["scan_status"], "completed")
        self.assertEqual(final["stop_reason"], "recommendation_feed_reached")
        self.assertEqual(final["page_count"], 2)
        self.assertEqual(final["item_count"], 2)
        names = [item["product_name"] for item in final["items"]]
        self.assertIn("纯棉短袖T恤男夏季新款", names)
        self.assertIn("无线蓝牙耳机半入耳式", names)
        self.assertNotIn("玄武1050", names, "feed cards must not leak into the cart")
        self.assertEqual(final["total_price"], 168.9)

        # The handoff file stays clean; the bulky page dump is local debug only.
        self.assertNotIn("pages", final)
        self.assertNotIn("screenshots", final)
        self.assertLess(len(json.dumps(final, ensure_ascii=False)), 2000)
        debug = self.read_debug()
        self.assertEqual(debug["pages"][1]["recommendation_seen"], True)
        self.assertEqual(
            debug["screencaps"], ["20260911_150000_CartLoopShoot.jpg"]
        )

        lines = self.history.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertEqual(record["item_count"], 2)
        self.assertEqual(record["run_id"], final["run_id"])

    def test_clear_ignores_previous_run(self) -> None:
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(reco_line("CartLoopOCR", 20, PAGE_ONE))
        self.invoke("--clear")
        self.invoke()
        output = self.read_output()
        self.assertEqual(output["item_count"], 0, "stale pages must not leak in")
        self.assertEqual(output["page_count"], 0)

    def test_ocr_miss_does_not_consume_page(self) -> None:
        self.invoke("--clear")
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(reco_miss_line("CartLoopOCR", 40))
            handle.write(reco_line("CartLoopOCR", 41, PAGE_ONE))
            handle.write(reco_miss_line("CartLoopOCR", 42))
            handle.write(reco_line("CartLoopOCR", 43, PAGE_TWO))
        self.invoke()
        self.assertEqual(self.read_output()["page_count"], 2)
        self.assertEqual([page["page"] for page in self.read_debug()["pages"]], [1, 2])

    def test_repeated_page_stops_the_scan(self) -> None:
        self.invoke("--clear")
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(reco_line("CartLoopOCR", 50, PAGE_ONE))
            handle.write(reco_line("CartLoopOCR", 51, PAGE_ONE))
            handle.write(reco_line("CartLoopOCR", 52, PAGE_TWO))
        self.invoke()
        output = self.read_output()
        self.assertEqual(output["stop_reason"], "no_change")
        self.assertEqual(output["page_count"], 1)
        self.assertEqual(output["item_count"], 1)

    def test_empty_cart_terminates(self) -> None:
        self.invoke("--clear")
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(
                reco_line(
                    "CartLoopOCR",
                    60,
                    [("购物车还是空的", [200, 700, 320, 50])],
                )
            )
        self.invoke("--finalize")
        output = self.read_output()
        self.assertEqual(output["scan_status"], "completed")
        self.assertEqual(output["stop_reason"], "bottom_detected")
        self.assertEqual(output["item_count"], 0)
        self.assertEqual(output["total_price"], 0)

    def test_numbered_legacy_nodes_still_parse(self) -> None:
        self.invoke("--clear")
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(reco_line("CartItemOCR_2", 30, PAGE_TWO))
            handle.write(reco_line("CartItemOCR_1", 31, PAGE_ONE))
        self.invoke()
        self.assertEqual(self.read_output()["page_count"], 2)
        self.assertEqual([page["page"] for page in self.read_debug()["pages"]], [1, 2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
