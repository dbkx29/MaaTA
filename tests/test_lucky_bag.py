"""Offline activity tests. No live URL, ADB session, or claim code is needed."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from src.device import Stopped, Word
from src.lucky_bag import (
    CHROME,
    PAGE,
    PDD,
    chrome_location,
    claim_target,
    correct_page,
    join_lucky_bag,
    join_target,
    open_page,
    outcome,
)


def word(text, y=600, x=100):
    return Word(text, [x, y, 60, 24], 0.95)


LIST = [
    word("可用福袋码97"),
    word("一键领码", 710, 510),
    word("123**4567", 830),
    word("λ使用", 835, 540),
    word("已使用", 1200),
]
DIALOG = [word("福袋码抢到已为你锁定"), word("复制并跳转", 950)]
INVITE = [word("邀请你加入队伍，抽现金或5折券"), word("立即加入抽福袋", 900)]
SUCCESS = [word("恭喜组队成功，可抽福袋奖励"), word("去首页解锁", 910)]


class BrowserTest(unittest.TestCase):
    def test_exact_site_and_address_bar(self):
        self.assertTrue(correct_page(PAGE))
        self.assertTrue(correct_page("cv.intgold.cn/pdd/"))
        for value in (
            None,
            "",
            "http://cv.intgold.cn/pdd",
            PAGE + "-other",
            "https://other.invalid/pdd",
        ):
            self.assertFalse(correct_page(value))
        ui = Mock(adb=["adb"])
        xml = f'''<hierarchy><node text="untrusted"/><node resource-id="{CHROME}:id/url_bar" text="{PAGE}"/></hierarchy>done'''
        with patch("src.lucky_bag.adb_output", side_effect=[xml, "no XML"]):
            self.assertEqual(chrome_location(ui), PAGE)
            self.assertIsNone(chrome_location(ui))
        ui.require_app.assert_called_with(CHROME)

    def test_missing_app_prevents_claim(self):
        ui = Mock(adb=["adb"])
        with (
            patch("src.lucky_bag.adb_output", return_value="package:" + PDD + ".other"),
            self.assertRaises(Stopped),
        ):
            open_page(ui)
        ui.tap.assert_not_called()

    def test_open_in_chrome_and_recheck(self):
        ui = Mock(adb=["adb"])
        ui.foreground.side_effect = [PDD, CHROME, CHROME]
        with (
            patch(
                "src.lucky_bag.adb_output", side_effect=["package:" + PDD + "\n", ""]
            ) as adb,
            patch("src.lucky_bag.chrome_location", side_effect=[None, PAGE]),
        ):
            open_page(ui)
        self.assertEqual(adb.call_args.args[0][-4:], ["-d", PAGE, "-p", CHROME])

    def test_live_row_and_invite_geometry(self):
        self.assertEqual(claim_target(LIST), (LIST[3], LIST[2]))
        self.assertEqual(claim_target(LIST[:2]), (LIST[1], LIST[0]))
        self.assertIsNone(claim_target([LIST[0], word("已使用", 700), *LIST[2:]]))
        self.assertIsNone(claim_target([LIST[0], LIST[2], word("领取", 950, 550)]))
        self.assertIsNone(join_target(INVITE[1:]))
        self.assertIsNone(join_target([word("邀请你加入队伍", 1000), INVITE[1]]))
        self.assertIsNone(outcome([word("解锁福袋奖励"), word("去解锁")]))


class LuckyBagTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.record = self.root / "data/lucky_bag.json"
        self.enterContext(patch("src.lucky_bag.open_page"))
        self.location = self.enterContext(
            patch("src.lucky_bag.chrome_location", return_value=PAGE)
        )

    def simulate(self, first, *screens, preview=False):
        self.ui = Mock()
        self.ui.foreground.side_effect = [app for app, _ in screens]
        self.ui.read.side_effect = [first] + [words for app, words in screens if app]
        return join_lucky_bag(self.ui, preview=preview, root=self.root)

    def test_one_submission_despite_slow_redirect_and_old_frames(self):
        result = self.simulate(
            LIST,
            (CHROME, LIST),
            (CHROME, DIALOG),
            (CHROME, DIALOG),
            (None, []),
            (PDD, [word("解锁福袋奖励")]),
            (PDD, INVITE),
            (PDD, INVITE),
            (PDD, SUCCESS),
        )
        self.assertEqual(result, "joined")
        self.assertEqual(
            self.ui.tap.call_args_list,
            [
                call(LIST[3], anchor=LIST[2], package=CHROME),
                call(DIALOG[1], anchor=DIALOG[0], package=CHROME),
                call(INVITE[1], anchor=INVITE[0], package=PDD),
            ],
        )
        persisted = json.loads(self.record.read_text())
        self.assertEqual(
            set(persisted), {"started_at", "updated_at", "status", "message"}
        )
        self.assertEqual(persisted["status"], "joined")
        page = (self.root / "data/dashboard.html").read_text()
        self.assertIn("奖励待解锁", page)
        self.assertNotIn(LIST[2].text, page)

    def test_preview_preserves_result_and_never_taps(self):
        self.record.parent.mkdir()
        self.record.write_text("{}")
        self.assertEqual(self.simulate(LIST, preview=True), "preview")
        self.ui.tap.assert_not_called()
        self.assertEqual(self.record.read_text(), "{}")

    def test_scroll_down_in_verified_chrome_only(self):
        ui = Mock()
        ui.read.side_effect = [[word("多多福袋组队")], LIST]
        self.assertEqual(join_lucky_bag(ui, preview=True, root=self.root), "preview")
        ui.scroll.assert_called_once_with(0.76, 0.42, package=CHROME)
        ui.tap.assert_not_called()
        self.assertFalse(self.record.exists())

    def test_resume_locked_code_and_already_joined(self):
        dialog = [DIALOG[0], word("点击并跳转", 910)]
        result = self.simulate(dialog, (PDD, [word("你已经加入该队伍")]))
        self.assertEqual(result, "already_joined")
        self.ui.tap.assert_called_once_with(dialog[1], anchor=dialog[0], package=CHROME)

    def test_no_codes_or_unclear_dialog(self):
        for words in (
            [word("可用福袋码（0）"), *LIST[1:]],
            [word("暂无可用福袋码")],
            [DIALOG[0], *LIST],
            [DIALOG[1], *LIST],
        ):
            with self.subTest(words=words), self.assertRaises(Stopped):
                self.simulate(words)
            self.ui.tap.assert_not_called()

    def test_stop_on_changed_origin_or_other_app(self):
        self.location.return_value = "example.invalid/pdd"
        with self.assertRaises(Stopped):
            self.simulate(LIST)
        self.ui.tap.assert_not_called()
        self.location.return_value = PAGE
        with self.assertRaises(Stopped):
            self.simulate(DIALOG, ("com.android.settings", INVITE))
        self.assertEqual(self.ui.tap.call_count, 1)
        self.ui.capture.assert_called_once_with(package=CHROME)

    def test_stop_on_guard_or_expiration(self):
        for message in (
            "分享给朋友",
            "需付款",
            "支付1元",
            "需购买",
            "需付0.01元",
            "请先授权",
            "是否打开",
            "队伍已满",
            "福袋码已失效",
        ):
            with self.subTest(message=message), self.assertRaises(Stopped):
                self.simulate(DIALOG, (PDD, [*INVITE, word(message)]))
            self.assertEqual(self.ui.tap.call_count, 1)
            self.assertEqual(json.loads(self.record.read_text())["status"], "stopped")

    def test_no_confirmation_no_second_click(self):
        with self.assertRaisesRegex(Stopped, "未识别到成功"):
            self.simulate(DIALOG, *[(PDD, INVITE)] * 6)
        self.assertEqual(self.ui.tap.call_count, 2)
        self.assertEqual(json.loads(self.record.read_text())["status"], "stopped")
