"""Screen states for the coin center, visits, and rewards. No device required."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from src.coins import (
    ALIPAY,
    PACKAGE,
    browse,
    center,
    collect_coins,
    external_visit,
    home_shortcut,
    milestone,
    progressed,
    run_tasks,
    task_rows,
)
from src.device import Device, Stopped, Word, alipay_redirect


def word(text, x, y, width=125):
    return Word(text, [x, y, width, 26], 0.99)


def home(signed):
    return [
        word("淘金币", 90, 100),
        word("30500" if signed else "30360", 250, 100, 82),
        word("已领取", 45, 355),
        word("赚更多金币" if signed else "签到领金币", 255, 430),
    ]


def panel(
    label="去完成", subtitle="浏览15秒得+30", title="你关注的商品都可抵", amount=30500
):
    return [
        word("淘金币", 90, 100),
        word(str(amount), 250, 101, 80),
        word("赚金币抵钱", 260, 315),
        word("今日累计奖励", 28, 410),
        word("3次任务", 258, 456),
        word(title + "(0/1)", 153, 529, 325),
        word(label, 580, 548, 96),
        word(subtitle, 152, 575),
    ]


class CoinTest(unittest.TestCase):
    def test_whole_home_line_finds_coin_not_red_packet(self):
        shortcut = home_shortcut(
            [word("红包签到领淘金币天猫国际菜鸟驿站", 137, 323, 445)]
        )
        self.assertAlmostEqual(shortcut[0].x + shortcut[1], 303, delta=6)
        self.assertIsNone(home_shortcut([word("淘金币抵1元", 265, 410)]))

    def test_sign_in_and_already_signed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui = Mock(height=1600, frame=np.full((1600, 720, 3), 200, dtype=np.uint8))
            ui.read.side_effect = [home(False), home(True), home(True)]
            collect_coins(ui, False, root=Path(tmp))
            path = Path(tmp) / "data/coin_sign.json"
            self.assertEqual(json.loads(path.read_bytes())["balance_change"], 140)
            collect_coins(ui, False, root=Path(tmp))
            self.assertEqual(json.loads(path.read_bytes())["sign_in"], "already_signed")
            ui.tap.assert_called_once()
            self.assertEqual(ui.tap.call_args.args[0].text, "签到领金币")

    def test_only_associate_same_row_with_safe_action(self):
        words = panel() + [
            word("去支付宝农场逛逛哟(0/1)", 155, 659),
            word("去逛逛", 580, 677),
            word("点击去逛", 152, 705),
            word("+50", 276, 705),
        ]
        rows = task_rows(words)
        self.assertEqual([r.seconds for r in rows], [15, 5])
        self.assertFalse(rows[0].external)
        self.assertTrue(rows[1].external)
        self.assertEqual(task_rows(words[3:]), [])
        self.assertEqual(task_rows(panel(subtitle="下滑浏览20秒+50"))[0].seconds, 20)
        self.assertEqual(task_rows(panel(subtitle="停留12s且下滑浏览"))[0].seconds, 12)
        self.assertEqual(
            task_rows(panel(subtitle="浏览页面10秒，需下滑+30"))[0].seconds, 10
        )
        for title, sub in [
            ("订阅店铺", "浏览5秒"),
            ("限时闪购", "下单最高+1000,浏览5秒+20"),
            ("发评价得金币", "浏览5秒"),
            ("拍立淘逛宝贝", "浏览5秒"),
            ("邀请好友", "点击去逛"),
            ("充值0元", "浏览5秒"),
            ("去支付宝农场逛逛哟", "支付得+50"),
            ("未知条目", "浏览+50"),
            ("搜索商品", "浏览5秒"),
            ("收藏频道", "下滑浏览10秒"),
            ("每日好物", "浏览5秒并加购"),
            ("每日好物", "浏览90秒"),
        ]:
            with self.subTest(title=title):
                self.assertIsNone(
                    task_rows(panel(title=title, subtitle=sub))[0].seconds
                )

    def test_milestone_needs_banner_and_corresponding_amount(self):
        words = panel() + [word("立即领取", 260, 457, 90), word("币+30", 270, 414, 80)]
        self.assertEqual(milestone(words).text, "币+30")
        self.assertIsNone(milestone(words[:-1]))
        self.assertIsNone(milestone(words[4:]))
        self.assertIsNone(
            milestone(panel() + [word("立即领取", 260, 950), word("币+30", 270, 910)])
        )

    def test_claim_only_collects_available_bonus_without_new_visit(self):
        ui = Mock(height=1600)
        ui.frame = np.full((1600, 720, 3), 200, dtype=np.uint8)
        bonus = panel() + [word("立即领取", 415, 457, 90), word("币+50", 426, 414, 80)]
        ui.read.side_effect = [bonus, bonus, panel(amount=30550), home(True)]
        report = {"visits": [], "claimed": []}
        run_tasks(ui, report, 0)
        ui.tap.assert_called_once()
        self.assertEqual(report["visits"], [])
        self.assertEqual(report["claimed"], ["累计任务奖励 币+50"])
        ui.scroll.assert_not_called()

    def test_progress_in_auto_credited_and_manual_flows(self):
        before = panel()
        task = task_rows(before)[0]
        self.assertTrue(progressed(before, panel("领取奖励"), task))
        self.assertTrue(progressed(before, panel(title="其他商品", amount=30530), task))
        self.assertFalse(progressed(before, panel(title="其他商品"), task))
        before.append(word("完成进度6/20", 30, 465))
        renamed = panel(title="发现精选好物") + [word("完成进度7/20", 30, 465)]
        self.assertTrue(progressed(before, renamed, task))

    def test_multi_visit_stops_retrying_unconfirmed_progress(self):
        first = panel(title="好物沉浸看", subtitle="浏览+50")
        second = panel(title="发现精选好物", subtitle="浏览+45", amount=30550)
        first[5] = word("好物沉浸看(0/5)", 152, 529)
        second[5] = word("发现精选好物(1/5)", 152, 529)
        ui = Mock()
        ui.read.side_effect = [
            first,
            first,
            second,
            second,
            second,
            second,
            second,
            home(True),
        ]
        ui.frame = np.full((1600, 720, 3), 200, dtype=np.uint8)
        ui.height = 1600
        report = {"visits": [], "claimed": []}
        with patch("src.coins.browse") as visit:
            run_tasks(ui, report, 5)
        self.assertEqual(visit.call_count, 2)
        self.assertEqual([v["confirmed"] for v in report["visits"]], [True, False])
        self.assertEqual(report["visits"][0]["balance_after"], 30550)

    def test_interrupt_preserves_verified_progress(self):
        ui = Mock(height=1600)
        first = panel()
        after = panel(title="浏览热卖商品", amount=30530)
        ui.read.side_effect = [first, first, after, after]
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch(
                    "src.coins.browse", side_effect=[None, Stopped("前台应用已变化")]
                ),
                self.assertRaises(Stopped),
            ):
                collect_coins(ui, True, root=Path(tmp))
            report = json.loads((Path(tmp) / "data/coin_tasks.json").read_text())
            self.assertEqual(report["status"], "stopped")
            self.assertEqual(report["balance_change"], 30)
            self.assertEqual([v["confirmed"] for v in report["visits"]], [True, False])

    @patch("src.coins.center", side_effect=[home(True), home(True)])
    @patch("src.coins.return_from_visit", return_value=panel("领取奖励"))
    @patch("src.coins.read_panel", side_effect=[panel(), panel(title="发评价得金币")])
    def test_loop_visits_then_claims_at_limit(self, read, returned, center):
        ui = Mock()
        report = {"visits": [], "claimed": []}
        run_tasks(ui, report, max_tasks=1)
        self.assertEqual(
            [c.args[0].text for c in ui.tap.call_args_list],
            ["赚更多金币", "去完成", "领取奖励"],
        )
        self.assertTrue(report["visits"][0]["confirmed"])
        self.assertEqual(report["claimed"], ["你关注的商品都可抵"])

    @patch("src.coins.time.monotonic")
    def test_browse_waits_and_scrolls(self, clock):
        elapsed = [0.0]

        def wait(t):
            elapsed[0] += t

        clock.side_effect = lambda: elapsed[0]
        ui = Mock(height=1600)
        ui.wait.side_effect = wait
        ui.read.side_effect = [[word("再看20秒", 90, 210)], []]
        visit = {}
        browse(ui, task_rows(panel())[0], visit)
        self.assertGreaterEqual(elapsed[0], 20)
        self.assertGreater(ui.scroll.call_count, 1)
        self.assertTrue(all(c.args[0] > c.args[1] for c in ui.scroll.call_args_list))
        ui.tap.assert_not_called()
        ui.back.assert_called_once()

    def test_external_visit_uses_back_only_and_rejects_unknown_packages(self):
        task = task_rows(panel(title="去蚂蚁庄园逛逛哟", subtitle="点击去逛+50"))[0]
        ui = Mock()
        ui.foreground.side_effect = [PACKAGE, ALIPAY, ALIPAY, PACKAGE]
        visit = {}
        external_visit(ui, task, visit)
        self.assertEqual(visit["app"], ALIPAY)
        ui.back.assert_called_once_with(ALIPAY)
        ui.capture.assert_not_called()
        ui.tap.assert_not_called()
        ui.scroll.assert_not_called()
        ui = Mock()
        ui.foreground.return_value = "another.app"
        with self.assertRaises(Stopped):
            external_visit(ui, task, {})
        ui.back.assert_not_called()
        ui.tap.assert_not_called()

    def test_partner_remains_in_foreground_after_back(self):
        task = task_rows(panel(title="去蚂蚁森林收能量", subtitle="点击去逛+50"))[0]
        ui = Mock()
        ui.foreground.return_value = ALIPAY
        external_visit(ui, task, {})
        ui.back.assert_called_once_with(ALIPAY)
        ui.launch.assert_called_once()
        ui.require_app.assert_called_once()
        ui.capture.assert_not_called()

    def test_taobao_alipay_redirect_returns_once(self):
        redirect = [
            word("←支付宝", 21, 99, 168),
            word("支", 265, 246, 222),
            word("便捷生活一点就好", 57, 441, 605),
        ]
        self.assertFalse(alipay_redirect(redirect[:1]))
        self.assertFalse(alipay_redirect(redirect[1:]))
        ui = Mock(height=1600)
        ui.tabs.return_value = []
        ui.read.side_effect = [redirect, redirect, panel()]
        self.assertEqual(center(ui), panel())
        ui.back.assert_called_once_with()
        ui.tap.assert_not_called()

    def test_changed_button_cancels_click(self):
        context = Mock()
        context.tasker.controller.info = {"adb_path": "adb", "adb_serial": "test"}
        device = Device(context)
        device.frame = np.zeros((1600, 720, 3), dtype=np.uint8)
        with (
            patch.object(
                device, "capture", side_effect=lambda *, package: device.frame.fill(255)
            ),
            self.assertRaises(Stopped),
        ):
            device.tap(word("去完成", 580, 675))
        device.controller.post_click.assert_not_called()

    def test_same_button_different_task_does_not_click(self):
        context = Mock()
        context.tasker.controller.info = {"adb_path": "adb", "adb_serial": "test"}
        device = Device(context)
        device.frame = np.zeros((1600, 720, 3), dtype=np.uint8)
        row = task_rows(panel())[0]
        with (
            patch.object(
                device,
                "capture",
                side_effect=lambda *, package: device.frame[529:555, 153:478].fill(255),
            ),
            self.assertRaises(Stopped),
        ):
            device.tap(row.button, anchor=row.title_word)
        device.controller.post_click.assert_not_called()
