"""One opt-in group join via the Android Chrome page and the official app."""

from __future__ import annotations

import re
import subprocess
from xml.etree import ElementTree

from tools.extract_cart_items import utc_timestamp, write_json

from .adb import adb_output
from .device import ROOT, Device, Stopped, Word, find
from .report import refresh

CHROME = "com.android.chrome"
PDD = "com.xunmeng.pinduoduo"
PAGE = "https://cv.intgold.cn/pdd"
GUARD = re.compile(
    r"授权|权限申请|是否允许|是否打开|允许打开|打开外部应用|确认打开|验证码|安全校验|登录后"
    r"|分享|邀请好友|发给好友|开通会员|(?:立即|确认|需要?|必须)购买|提交订单|立即下单|下单后"
    r"|付费|付款|支付(?!宝)|付[¥￥0-9]|需消费|同意并继续|同意并打开"
)
EXPIRED = re.compile(
    r"已满员|队伍已满|已过期|已失效|已被使用|已被抢|组队失败|已达上限|次数用完|活动已结束"
)
LOCKED = r".*福袋码.*(?:锁定|抢到|成功|已领取).*|.*(?:抢到|领取成功|已锁定).*福袋码.*"
MASK = re.compile(r"\d{2,5}[*＊•]{1,6}\d{2,5}")


def chrome_location(ui: Device) -> str | None:
    """Read only Chrome's own address bar. Never persist the window dump."""
    ui.require_app(CHROME)
    try:
        xml = adb_output(
            [*ui.adb, "exec-out", "uiautomator", "dump", "/dev/tty"], timeout=8
        )
        start = xml.index("<hierarchy")
        tree = ElementTree.fromstring(
            xml[start : xml.index("</hierarchy>") + len("</hierarchy>")]
        )
    except (
        ValueError,
        ElementTree.ParseError,
        subprocess.TimeoutExpired,
        RuntimeError,
    ):
        return None
    for el in tree.iter("node"):
        if el.get("resource-id") == CHROME + ":id/url_bar":
            return el.get("text", "").strip()
    return None


def correct_page(address: str | None) -> bool:
    return bool(
        address
        and address.removeprefix("https://").rstrip("/")
        == PAGE.removeprefix("https://")
    )


def open_page(ui: Device):
    ui.check()
    packages = adb_output([*ui.adb, "shell", "pm", "list", "packages", PDD], timeout=8)
    if "package:" + PDD not in packages.splitlines():
        raise Stopped("手机上未检测到拼多多，未领取福袋码")
    if ui.foreground() == CHROME and correct_page(chrome_location(ui)):
        return
    ui.check()
    adb_output(
        [
            *ui.adb,
            "shell",
            "am",
            "start",
            "-a",
            "android.intent.action.VIEW",
            "-d",
            PAGE,
            "-p",
            CHROME,
        ],
        timeout=12,
    )
    ui.wait(1.5)
    for _ in range(3):
        if ui.foreground() == CHROME and correct_page(chrome_location(ui)):
            return
        ui.wait(0.8)
    raise Stopped("未能确认手机 Chrome 地址，请打开 cv.intgold.cn/pdd，完成验证后重试")


def screen(ui: Device, package: str) -> list[Word]:
    ui.capture(package=package)
    words = ui.read(node="LuckyBagOCR")
    if any(GUARD.search(w.text) for w in words):
        raise Stopped("遇到付费、分享、授权或验证提示，已停止")
    return words


def claim_target(words: list[Word]) -> tuple[Word, Word] | None:
    """Only pick a live row. The history and report buttons can look similar."""
    heading = find(words, r"可用福袋码[（(]?\d*[）)]?")
    if not heading:
        return None
    if re.fullmatch(r"可用福袋码[（(]?0[）)]?", heading.text):
        raise Stopped("目前没有可用福袋码")
    history = min(
        (w.y for w in words if w.y > heading.y and w.text.startswith("已使用")),
        default=10000,
    )
    section = [w for w in words if heading.y < w.y < history]
    for code in sorted(section, key=lambda w: w.y):
        if not MASK.fullmatch(code.text):
            continue
        for button in section:
            if (
                re.fullmatch(r"[↗→λ↖/]?(?:使用|领取)", button.text)
                and button.x > code.x + 120
                and abs(button.y - code.y) <= 46
            ):
                return button, code
    automatic = find(section, r"一?键(?:领码|领取)")
    if automatic and automatic.y - heading.y < 200:
        return automatic, heading
    return None


def redirect_target(words: list[Word]) -> tuple[Word, Word] | None:
    title = find(words, LOCKED)
    button = find(words, r"(?:复制|点击)并跳转(?:拼多多)?")
    if title and button and title.y < button.y:
        return button, title
    return None


def join_target(words: list[Word]) -> tuple[Word, Word] | None:
    invite = find(words, r"邀请[你您]加入队伍.*|.*邀请[你您]一起抽福袋")
    button = find(words, "立即加入抽福袋")
    if invite and button and 0 < button.y - invite.y < 640:
        return button, invite
    return None


def outcome(words: list[Word]) -> str | None:
    if find(
        words,
        r"(?:恭喜)?组队成功[，,！!]?可抽福袋奖励.*|(?:恭喜)?(?:加入|组队)成功[！!]?",
    ):
        return "joined"
    if find(
        words, r"(?:你|您)?已(?:经)?(?:加入该队伍|参与本轮抽福袋|加入本次抽福袋).*"
    ):
        return "already_joined"
    if any(EXPIRED.search(w.text) for w in words):
        raise Stopped("福袋或组队名额已失效，本次不再领码")
    return None


def tap_pair(ui, pair, package):
    button, anchor = pair
    ui.tap(button, anchor=anchor, package=package)


def find_entry(ui: Device) -> tuple[str, tuple[Word, Word]]:
    """A verified tab may already contain a locked code. Never claim a second one."""
    open_page(ui)
    for step in range(5):
        words = screen(ui, CHROME)
        redirect = redirect_target(words)
        if redirect:
            return "redirect", redirect
        if find(words, LOCKED) or find(words, r".*并跳转.*|仅复制.*"):
            raise Stopped("福袋码弹窗未识别完整，请手动检查，未再次领码")
        if any(
            re.search(r"暂无可用|没有可用|无可用码|暂无福袋码", w.text) for w in words
        ):
            raise Stopped("目前没有可用福袋码")
        claim = claim_target(words)
        if claim:
            return "claim", claim
        if step == 4 or find(words, r"已使用.*|举报异常福袋码"):
            break
        if find(words, r".*(?:多多福袋组队|福袋码|立即发布|闪助力|ACDOG\.cn).*"):
            ui.scroll(0.76, 0.42, package=CHROME)
        else:
            ui.wait(1)
    raise Stopped("未找到可用福袋码，请检查当前页面")


def run_flow(ui: Device, preview: bool) -> str:
    step, target = find_entry(ui)
    if preview:
        print("已找到福袋入口，预览结束，未点击", flush=True)
        return "preview"

    # Chrome can hide its address bar on scroll. open_page already verified it.
    location = chrome_location(ui)
    if location is not None and not correct_page(location):
        raise Stopped("浏览器页面已变化，已取消操作")
    jumped = step == "redirect"
    print(
        "福袋码已锁定，正在跳转" if jumped else "在可用列表中领取一个福袋码", flush=True
    )
    tap_pair(ui, target, CHROME)

    # Never retry a click. Allow transient missing focus and app loading screens.
    submitted = False
    reads = 0
    for _ in range(24):
        package = ui.foreground()
        if package is None:
            ui.wait(0.6)
            continue
        if package not in (PDD, CHROME) or (submitted and package != PDD):
            raise Stopped("跳转到了其他应用或系统提示，请在手机上核对")
        words = screen(ui, package)
        reads += 1
        if package == CHROME:
            if any(EXPIRED.search(w.text) for w in words):
                raise Stopped("福袋码已失效，本次不再领码")
            redirect = redirect_target(words)
            if redirect and not jumped:
                location = chrome_location(ui)
                if location is not None and not correct_page(location):
                    raise Stopped("浏览器页面已变化，已取消跳转")
                print("福袋码已锁定，正在跳转", flush=True)
                tap_pair(ui, redirect, CHROME)
                jumped = True
                reads = 0
        elif jumped:
            result = outcome(words)
            if result:
                return result
            if not submitted and (invite := join_target(words)):
                print("已确认组队邀请，点击立即加入抽福袋", flush=True)
                tap_pair(ui, invite, PDD)
                submitted = True
                reads = 0
        else:
            raise Stopped("未确认福袋码跳转，已停止操作")
        if reads >= 5:
            break
        ui.wait(0.65)
    if submitted:
        raise Stopped("已点击加入，未识别到成功提示，请在手机上确认")
    raise Stopped("未确认跳转或未找到组队邀请，本次不再领码")


def join_lucky_bag(ui: Device, *, preview=False, root=ROOT):
    if preview:
        return run_flow(ui, True)
    result = {
        "started_at": utc_timestamp(),
        "status": "stopped",
        "message": "未完成，请在手机上核对",
    }
    try:
        status = run_flow(ui, False)
        message = "组队成功，奖励待解锁" if status == "joined" else "本轮已参与"
        result.update(status=status, message=message)
        print(message, flush=True)
        return status
    except Stopped as error:
        result["message"] = str(error)
        raise
    finally:
        result["updated_at"] = utc_timestamp()
        write_json(root / "data/lucky_bag.json", result)
        refresh(root)
