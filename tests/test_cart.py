"""No phone or account data is used by these tests."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.cart import scan_cart
from src.device import Stopped, Word
from tools.extract_cart_items import (
    build_outputs,
    default_state,
    price_value,
    utc_timestamp,
)


def page(*lines):
    return {
        "detail": {
            "all": [
                {"box": [x, y, 200, 26], "score": 0.99, "text": text}
                for x, y, text in lines
            ]
        }
    }


def extract(*pages):
    return build_outputs(
        [{"page": i, "result": p} for i, p in enumerate(pages, 1)],
        default_state(utc_timestamp()),
        "completed",
    )[0]


class CartTest(unittest.TestCase):
    def test_grouped_shops_and_variants(self):
        first = page(
            (89, 210, "未命名分组"),
            (275, 300, "服务器内存条"),
            (275, 342, "单条 8GB 2133MHz 1R×4>"),
            (275, 390, "淘金币抵1元"),
            (275, 435, "平台加补后¥198.7 ¥210"),
            (275, 510, "天猫小店甲>"),
            (275, 570, "服务器内存条"),
            (275, 615, "单条 16GB 2133MHz>"),
            (275, 700, "¥201"),
            (275, 777, "天猫小店乙>"),
        )
        second = page(
            (275, 190, "平台加补后¥198.7 ¥210"),
            (275, 265, "天猫小店甲>"),
            (275, 325, "服务器内存条"),
            (275, 370, "单条 16GB 2133MHz>"),
            (275, 455, "¥201"),
            (275, 532, "天猫小店乙>"),
            (275, 592, "服务器内存条"),
            (275, 640, "单条 32GB 2133MHz>"),
            (275, 722, "¥201"),
            (275, 815, "天猫小店乙>"),
            (350, 914, "合计:¥1000"),
            (26, 960, "¥999优惠后"),
            (390, 980, "¥29"),
        )
        result = extract(first, second)
        self.assertEqual(result["item_count"], 3)
        self.assertEqual(result["total_price"], 600.7)
        self.assertEqual(
            [i["shop_name"] for i in result["items"]],
            ["天猫小店甲", "天猫小店乙", "天猫小店乙"],
        )
        self.assertEqual(result["items"][0]["product_name"], "服务器内存条")
        self.assertEqual(result["items"][0]["sku"], "单条 8GB 2133MHz 1R×4")

    def test_unavailable_rows_are_not_free_or_merged_on_the_same_page(self):
        result = extract(
            page(
                (90, 220, "天猫甲店>"),
                (274, 290, "数据线"),
                (274, 335, "所选款式缺货，请重新选择>"),
                (274, 420, "所选款式已不能购买"),
                (274, 480, "数据线"),
                (274, 610, "宝贝已不能购买"),
                (274, 680, "固态硬盘"),
                (274, 810, "¥1,299.80"),
                (25, 1080, "¥88"),
            )
        )
        self.assertEqual(result["unavailable_count"], 2)
        self.assertEqual(result["item_count"], 1)
        self.assertEqual(result["total_price"], 1299.8)
        self.assertIsNone(result["unavailable_items"][0]["price"])
        self.assertEqual(result["items"][0]["product_name"], "固态硬盘")

    def test_price_formats(self):
        self.assertEqual(price_value("平台加补后￥98,60 ￥120"), 98.60)
        self.assertEqual(price_value("¥1,199"), 1199.0)
        self.assertIsNone(price_value("SONY1000"))

    @patch("src.cart.open_cart")
    def test_repeated_page_with_no_count_does_not_publish(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            ui = Mock(height=1600)
            ui.read.return_value = [
                Word("购物车", [25, 105, 155, 34], 0.99),
                Word("独立商品", [275, 330, 300, 28], 0.99),
                Word("¥79.98", [275, 460, 120, 36], 0.99),
            ]
            with self.assertRaises(Stopped):
                scan_cart(ui, 2, Path(tmp))
            self.assertFalse((Path(tmp) / "data/cart_items.json").exists())
            self.assertFalse((Path(tmp) / "data/price_history.jsonl").exists())

    @patch("src.cart.open_cart")
    def test_publish_only_when_verified(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ui = Mock(height=1600)
            ui.read.return_value = [
                Word("购物车 (1)", [25, 105, 155, 34], 0.99),
                Word("独立商品", [275, 330, 300, 28], 0.99),
                Word("¥79.98", [275, 460, 120, 36], 0.99),
                Word("¥1799", [23, 1030, 120, 36], 0.99),
            ]
            scan_cart(ui, 2, root)
            snapshot = root / "data/cart_items.json"
            history = root / "data/price_history.jsonl"
            before = snapshot.read_bytes()
            self.assertEqual(json.loads(before)["total_price"], 79.98)
            self.assertEqual(json.loads(before)["cart_count"], 1)
            self.assertEqual(
                json.loads(history.read_bytes())["run_id"], json.loads(before)["run_id"]
            )
            ui.read.return_value[0] = Word("购物车(2)", [25, 105, 155, 34], 0.99)
            with self.assertRaises(Stopped):
                scan_cart(ui, 2, root)
            ui.read.return_value = [
                Word("购物车", [25, 105, 155, 34], 0.99),
                Word("¥199", [24, 880, 100, 30], 0.99),
            ]
            with self.assertRaises(Stopped):
                scan_cart(ui, 2, root)
            self.assertEqual(snapshot.read_bytes(), before)
            self.assertEqual(len(history.read_text().splitlines()), 1)
