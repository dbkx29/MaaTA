"""The report is generated locally from recorded data, with no phone required."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.actions import TaobaoAction
from src.coins import collect_coins
from src.device import Word
from src.report import cart_data, refresh, render
from tools.extract_cart_items import write_json


class ReportTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = self.root / "data"
        self.data.mkdir()
        self.first = {
            "product_name": "新品 DDR4",
            "sku": "8 GB",
            "price": 25,
            "shop_name": "甲",
        }
        self.latest = {
            "run_id": "2",
            "updated_at": "2026-10-02T00:00:00+00:00",
            "scan_status": "completed",
            "items": [self.first],
            "total_price": 25,
            "page_count": 1,
        }

    def read_page(self):
        text = (self.data / "dashboard.html").read_text()
        return json.loads(
            re.search(
                r'<script id="dataset" type="application/json">(.*?)</script>',
                text,
                re.S,
            )[1]
        )

    def test_no_records_and_unfinished_scan(self):
        self.assertTrue(render(self.root).exists())
        self.assertEqual(self.read_page()["cart"]["items"], [])
        self.assertEqual(self.read_page()["coins"]["events"], [])
        write_json(
            self.data / "cart_items.json", dict(self.latest, scan_status="running")
        )
        self.assertEqual(cart_data(self.data)["items"], [])

    def test_variants_history_and_missing_price(self):
        older = dict(self.first, product_name="新品DDR4", sku="8gb", price=26)
        records = [
            {
                "run_id": "1",
                "recorded_at": "2026-10-01T00:00:00+00:00",
                "items": [
                    older,
                    dict(older, sku="16 GB", price=42),
                    dict(older, shop_name="乙", price=30),
                ],
            },
            dict(self.latest, recorded_at=self.latest["updated_at"]),
        ]
        (self.data / "price_history.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in records)
        )
        write_json(
            self.data / "cart_items.json",
            dict(
                self.latest,
                unavailable_items=[dict(self.first, sku="32 GB", price=None)],
            ),
        )
        render(self.root)
        cart = self.read_page()["cart"]
        self.assertEqual(cart["scans"], 2)
        self.assertEqual([v[1] for v in cart["items"][0]["points"]], [26, 25])
        self.assertEqual(cart["items"][1]["points"], [])
        self.assertIsNone(cart["items"][1]["price"])

    def test_literal_ocr_and_incomplete_journal_line(self):
        self.latest["items"][0]["product_name"] = "颜色 </script> & 尺码"
        write_json(self.data / "cart_items.json", self.latest)
        (self.data / "coin_history.jsonl").write_text(
            '{"at":"2026-12-30T01:00:00+00:00","title":"签到","balance":100}\n{'
        )
        text = render(self.root).read_text()
        self.assertNotIn("颜色 </script>", text)
        self.assertEqual(
            self.read_page()["cart"]["items"][0]["name"], self.first["product_name"]
        )
        self.assertEqual(self.read_page()["coins"]["events"][0]["balance"], 100)
        (self.data / "cart_items.json").write_text("{")
        refresh(self.root)
        self.assertEqual((self.data / "dashboard.html").read_text(), text)

    def test_sign_in_appends_observations_and_updates_page(self):
        before = [
            Word("1500", [255, 105, 90, 28], 0.99),
            Word("签到领金币", [230, 450, 150, 28], 0.99),
        ]
        after = [
            Word("1640", [255, 105, 90, 28], 0.99),
            Word("赚更多金币", [230, 450, 150, 28], 0.99),
        ]
        with patch("src.coins.center", side_effect=[before, after, after]):
            collect_coins(Mock(), False, root=self.root)
            collect_coins(Mock(), False, root=self.root)
        events = self.read_page()["coins"]["events"]
        self.assertEqual([r["balance"] for r in events], [1500, 1640, 1640])
        self.assertEqual(events[-1]["title"], "已签到")

    def test_mxu_report_action_needs_no_device_interaction(self):
        with patch("src.actions.Device") as device, patch("src.actions.show") as show:
            self.assertTrue(
                TaobaoAction().run(None, Mock(custom_action_name="OpenReport"))
            )
            device.assert_not_called()
            show.assert_called_once()
