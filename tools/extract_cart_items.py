#!/usr/bin/env python3
"""Extract cart records from Maa OCR details. The CLI also accepts legacy logs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable
from datetime import datetime, timezone
from difflib import SequenceMatcher
from itertools import groupby
from pathlib import Path
from typing import Any

PRICE_RE = re.compile(
    r"(?:[¥￥]|(?<![a-zA-Z])Y)\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:[.,]\d{1,2})?)"
)
OCR_NODE_RE = re.compile(r"CartLoopOCR|CartItemOCR_(\d+)")
# Taobao renders one of these headers right after the last real cart row.
BOTTOM_HINT_RE = re.compile(
    r"猜你喜欢|为你推荐|可能你还喜欢|你可能还喜欢|已经到底|到底啦|没有更多|暂无更多|更多推荐|购物车还是空的|空空如也|购物车为空|购物车空空|还没有加购"
)
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
SCHEMA_VERSION = 4
# Prices further left than this belong to the recommendation grid's left column.
FEED_EDGE = 120
NON_NAME_HINTS = (
    "免息",
    "红包",
    "优惠",
    "抵",
    "退货",
    "价保",
    "运费",
    "比加购降",
    "领红包",
    "常购",
    "筛选",
    "全选",
    "结算",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--debug", type=Path)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--screencap-dir", type=Path)
    parser.add_argument("--max-pages", type=int, default=15)
    parser.add_argument(
        "--clear",
        action="store_true",
        help="start a new scan and remember the current log offset",
    )
    parser.add_argument(
        "--finalize",
        action="store_true",
        help="finish the scan, collect screenshots and append price history",
    )
    return parser.parse_args()


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_id_from(timestamp: str) -> str:
    return re.sub(r"[^0-9]", "", timestamp)[:14]


def clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()


def normalize_text(value: str) -> str:
    return re.sub(r"[\s·•,，。:：;；|丨/\\<>《》()（）\[\]【】-]", "", value).lower()


# --------------------------------------------------------------------------- #
# MaaFramework log parsing
# --------------------------------------------------------------------------- #


def decode_result_from_line(line: str) -> dict[str, Any] | None:
    """Return the recognition payload embedded in one MaaFramework log line."""
    marker = "reco [result="
    start = line.find(marker)
    if start < 0:
        return None
    payload = line[start + len(marker) :]
    try:
        result, _ = json.JSONDecoder().raw_decode(payload)
    except json.JSONDecodeError:
        return None
    if not isinstance(result, dict):
        return None
    return result


def has_box(result: dict[str, Any]) -> bool:
    """True when a recognition actually hit.

    MaaFramework logs a ``reco`` line for misses as well, with ``box: null``.
    Only hits describe a visible cart page, so misses must not consume a page
    number.
    """
    box = result.get("box")
    return (
        isinstance(box, list)
        and len(box) == 4
        and all(isinstance(value, (int, float)) for value in box)
    )


def read_pages(log_path: Path, offset: int) -> list[dict[str, Any]]:
    """Read every cart OCR hit written after ``offset``, in log order."""
    try:
        with log_path.open("rb") as handle:
            handle.seek(max(offset, 0))
            text = handle.read().decode("utf-8", errors="replace")
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise SystemExit(f"cannot read Maa log {log_path}: {exc}") from exc

    pages: list[dict[str, Any]] = []
    sequence = 0
    for line in text.splitlines():
        result = decode_result_from_line(line)
        if result is None or not has_box(result):
            continue
        name = str(result.get("name", ""))
        if not OCR_NODE_RE.fullmatch(name):
            continue
        detail = result.get("detail")
        if not isinstance(detail, dict) or not isinstance(detail.get("all"), list):
            continue
        match = re.fullmatch(r"CartItemOCR_(\d+)", name)
        if match:
            page = int(match.group(1))
        else:
            sequence += 1
            page = sequence
        pages.append({"page": page, "result": result})

    pages.sort(key=lambda item: item["page"])
    return pages


# --------------------------------------------------------------------------- #
# OCR -> cart rows
# --------------------------------------------------------------------------- #


def ocr_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    detail = result.get("detail")
    values = detail.get("all", []) if isinstance(detail, dict) else []
    rows: list[dict[str, Any]] = []
    for item in values:
        if not isinstance(item, dict):
            continue
        box = item.get("box")
        text = clean_text(item.get("text"))
        if (
            not isinstance(box, list)
            or len(box) != 4
            or not all(isinstance(n, (int, float)) for n in box)
            or not text
        ):
            continue
        x, y, width, height = (float(n) for n in box)
        rows.append(
            {
                "text": text,
                "box": [round(n) for n in (x, y, width, height)],
                "score": round(float(item.get("score", 0.0)), 6),
                "x": x,
                "y": y,
                "right": x + width,
                "center_y": y + height / 2,
                "height": height,
            }
        )
    return sorted(rows, key=lambda item: (item["center_y"], item["x"]))


def merge_lines(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge adjacent OCR boxes into visual text lines."""
    lines: list[dict[str, Any]] = []
    for row in rows:
        target: dict[str, Any] | None = None
        for candidate in reversed(lines[-3:]):
            tolerance = max(10.0, min(row["height"], candidate["height"]) * 0.65)
            horizontal_gap = max(
                row["x"] - candidate["right"],
                candidate["x"] - row["right"],
                0.0,
            )
            if (
                abs(row["center_y"] - candidate["center_y"]) <= tolerance
                and horizontal_gap <= 18.0
            ):
                target = candidate
                break
        if target is None:
            lines.append(
                {
                    "text": row["text"],
                    "box": row["box"].copy(),
                    "x": row["x"],
                    "y": row["y"],
                    "right": row["right"],
                    "center_y": row["center_y"],
                    "height": row["height"],
                }
            )
            continue
        if row["x"] < target["x"]:
            target["text"] = row["text"] + target["text"]
        else:
            target["text"] += row["text"]
        left = min(target["x"], row["x"])
        top = min(target["y"], row["y"])
        right = max(target["right"], row["right"])
        bottom = max(target["y"] + target["height"], row["y"] + row["height"])
        target.update(
            {
                "x": left,
                "y": top,
                "right": right,
                "center_y": (top + bottom) / 2,
                "height": bottom - top,
                "box": [
                    round(left),
                    round(top),
                    round(right - left),
                    round(bottom - top),
                ],
            }
        )
    return lines


def price_value(text: str) -> float | None:
    match = PRICE_RE.search(text.replace(" ", ""))
    if not match:
        return None
    amount = match.group(1)
    if re.search(r",\d{3}(?:[.,]|$)", amount):
        amount = amount.replace(",", "")
    return float(amount.replace(",", "."))


SHOP_PREFIX = re.compile(r"^(?:淘[宝寶]|天猫|淘工厂)")


def is_shop_line(text: str) -> bool:
    return bool(
        SHOP_PREFIX.match(text) or re.search(r"(?:旗舰店|专营店|专卖店|店铺)[>》]?$", text)
    ) and not (price_value(text) is not None or "淘金币" in text)


UNAVAILABLE = re.compile(r"已不能购买|无法购买|商品已下架|宝贝已下架|商品失效|已售罄")
QUANTITY = re.compile(r"[×xX*]\s*\d+$")


def is_name_candidate(text: str) -> bool:
    return (
        len(normalize_text(text)) >= 2
        and price_value(text) is None
        and not is_shop_line(text)
        and not QUANTITY.fullmatch(text)
        and not UNAVAILABLE.search(text)
        and not any(hint in text for hint in NON_NAME_HINTS)
        and not re.search(
            r"未命名分组|请重新选择|款式缺货|明细>|找同款|补贴高至|满\d+减|^反馈$|^顶部$",
            text,
        )
    )


def extract_page_items(
    page_number: int, result: dict[str, Any], recorded_at: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool, bool]:
    """Match a price or unavailable label to its own row, including grouped carts."""
    rows = ocr_rows(result)
    raw_ocr = [{k: row[k] for k in ("text", "box", "score")} for row in rows]
    # Keep thumbnail text and the quantity badge separate from the title column.
    quantities = [r for r in rows if r["x"] > 550 and QUANTITY.fullmatch(r["text"])]
    lines = merge_lines([r for r in rows if r["x"] < 220]) + merge_lines(
        [r for r in rows if r["x"] >= 220 and r not in quantities]
    )
    lines.sort(key=lambda line: line["center_y"])
    hint = next((r for r in lines if BOTTOM_HINT_RE.search(r["text"])), None)
    feed = next(
        (
            r
            for r in lines
            if price_value(r["text"]) is not None
            and (r["x"] < FEED_EDGE or ("已售" in r["text"] and r["x"] > 350))
        ),
        None,
    )
    for boundary in (hint, feed):
        if boundary:
            lines = [r for r in lines if r["center_y"] < boundary["center_y"] - 12]

    shops = [r for r in lines if is_shop_line(r["text"])]
    items = []
    previous = -1
    for marker in lines:
        text, y = marker["text"], marker["center_y"]
        if marker["x"] < 220 or re.search(
            r"合计|小计|已售\d|优惠券|已省|运费|^比加购降", text
        ):
            continue
        value = price_value(text)
        if value is None and not UNAVAILABLE.search(text):
            continue
        # The title starts at the same height as ×N. The next line is often
        # a longer SKU. A cut-off SKU at the top cannot stand in for a title.
        choices = [
            r
            for r in lines
            if 220 <= r["x"] < 575
            and max(previous + 10, y - 230) <= r["center_y"] < y - 18
            and is_name_candidate(r["text"])
        ]
        previous = y
        if not choices:
            continue
        badges = [
            q
            for q in quantities
            if any(abs(q["center_y"] - r["center_y"]) <= 20 for r in choices)
        ]
        badge = badges[-1] if badges else None
        title = (
            min(choices, key=lambda r: abs(r["center_y"] - badge["center_y"]))
            if badge
            else choices[0]
        )
        if not badge and re.search(r"[>》]$", title["text"]):
            continue
        sku = next(
            (
                r["text"].rstrip(" >》")
                for r in choices
                if 23 <= r["center_y"] - title["center_y"] <= 66
                and abs(r["x"] - title["x"]) < 40
            ),
            None,
        )

        # Grouped rows put the shop BELOW each price. A header for the next
        # independent shop starts further left and belongs to the next row.
        footer = next(
            (r for r in shops if r["x"] >= 220 and 16 < r["center_y"] - y < 118), None
        )
        header = next(
            (
                r
                for r in reversed(shops)
                if 0 < title["center_y"] - r["center_y"] < 420
                and (
                    r["x"] < 220 or not SHOP_PREFIX.match(r["text"])
                )
            ),
            None,
        )
        if header and any(
            r["x"] < 220
            and "分组" in r["text"]
            and header["center_y"] < r["center_y"] < y
            for r in lines
        ):
            header = None
        shop = footer or header
        items.append(
            {
                "product_name": title["text"],
                "sku": sku,
                "category": None,
                "price": value,
                "price_text": text,
                "shop_name": shop["text"].rstrip(" >》") if shop else None,
                "page": page_number,
                "ocr_box": marker["box"],
                "recorded_at": recorded_at,
            }
        )
    return items, raw_ocr, hint is not None, feed is not None


def same_row(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Only align matching variants from overlapping pages."""
    if left["price"] != right["price"]:
        return False
    for key in ("sku", "shop_name"):
        a, b = (normalize_text(item.get(key) or "") for item in (left, right))
        if a and b and a != b:
            return False
    a, b = (normalize_text(item["product_name"]) for item in (left, right))
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.90


def deduplicate_items(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    # Match suffix to prefix. Two indistinguishable sold-out rows on the same
    # screen really are two rows and must both count toward the cart total.
    result: list[dict[str, Any]] = []
    for _, group in groupby(items, key=lambda r: r["page"]):
        page = list(group)
        overlap = min(len(result), len(page))
        while overlap and not all(
            same_row(a, b) for a, b in zip(result[-overlap:], page)
        ):
            overlap -= 1
        if overlap:
            for existing, item in zip(result[-overlap:], page):
                for key in ("shop_name", "sku"):
                    if not existing.get(key):
                        existing[key] = item.get(key)
        result.extend(page[overlap:])
    return result


# --------------------------------------------------------------------------- #
# Run state
# --------------------------------------------------------------------------- #


def default_state(now: str) -> dict[str, Any]:
    return {
        "run_id": run_id_from(now),
        "started_at": now,
        "started_at_epoch": datetime.now(timezone.utc).timestamp(),
        "log_offset": 0,
        "max_pages": 0,
        "screencap_baseline": [],
    }


def read_state(state_path: Path | None, now: str) -> dict[str, Any]:
    if state_path is None:
        return default_state(now)
    try:
        value = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default_state(now)
    if not isinstance(value, dict):
        return default_state(now)
    state = default_state(now)
    state.update({key: value[key] for key in state if key in value})
    if not isinstance(state["screencap_baseline"], list):
        state["screencap_baseline"] = []
    return state


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def screencap_names(directory: Path | None) -> list[str]:
    if directory is None or not directory.is_dir():
        return []
    return sorted(
        entry.name
        for entry in directory.iterdir()
        if entry.is_file() and entry.suffix.lower() in IMAGE_SUFFIXES
    )


def collect_new_screenshots(
    directory: Path | None, state: dict[str, Any]
) -> list[Path]:
    if directory is None or not directory.is_dir():
        return []
    baseline = set(state.get("screencap_baseline") or [])
    started_at = float(state.get("started_at_epoch") or 0.0) - 2.0
    found: list[tuple[float, str, Path]] = []
    for entry in directory.iterdir():
        if not entry.is_file() or entry.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        if entry.name in baseline:
            continue
        try:
            modified = entry.stat().st_mtime
        except OSError:
            continue
        if modified < started_at:
            continue
        found.append((modified, entry.name, entry))
    found.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in found]


# --------------------------------------------------------------------------- #
# Output building
# --------------------------------------------------------------------------- #


def page_signature(raw_ocr: list[dict[str, Any]]) -> tuple[str, ...]:
    """Order-independent fingerprint of one page's OCR text.

    Two consecutive pages with the same fingerprint mean the swipe did not
    move the list, so the scan is stuck and the remaining pages are dropped.
    """
    return tuple(sorted(str(row.get("text", "")) for row in raw_ocr))


def build_outputs(
    pages: list[dict[str, Any]],
    state: dict[str, Any],
    status: str,
    screenshot_names: list[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (handoff_output, local_debug_output).

    ``cart_items.json`` is the only file the downstream AstrBot reads, so it
    stays small and stable: items plus run metadata, no per-page OCR dump.
    Everything bulky and local lives in the debug file instead.
    """
    run_id = str(state.get("run_id") or "")
    started_at = str(state.get("started_at") or utc_timestamp())
    max_pages = int(state.get("max_pages") or 0)
    page_outputs: list[dict[str, Any]] = []
    all_items: list[dict[str, Any]] = []
    terminal_seen = False
    stuck_seen = False
    previous_signature: tuple[str, ...] | None = None
    for entry in pages:
        items, raw_ocr, hint, feed = extract_page_items(
            int(entry["page"]), entry["result"], started_at
        )
        signature = page_signature(raw_ocr)
        if previous_signature is not None and signature == previous_signature:
            stuck_seen = True
            break
        previous_signature = signature
        all_items.extend(items)
        page_outputs.append(
            {
                "page": int(entry["page"]),
                "recommendation_seen": feed,
                "bottom_hint": hint,
                "items": items,
                "ocr": raw_ocr,
            }
        )
        if feed or hint:
            # The recommendation grid starts here; nothing after it is cart data.
            terminal_seen = True
            break

    unique = deduplicate_items(all_items)
    items = [r for r in unique if r["price"] is not None]
    unavailable = [r for r in unique if r["price"] is None]
    if terminal_seen and page_outputs and page_outputs[-1]["recommendation_seen"]:
        stop_reason = "recommendation_feed_reached"
    elif terminal_seen:
        stop_reason = "bottom_detected"
    elif stuck_seen:
        stop_reason = "no_change"
    elif max_pages and len(page_outputs) >= max_pages:
        stop_reason = "max_pages_reached"
    else:
        stop_reason = "ended"

    updated_at = utc_timestamp()
    total = round(sum(float(item["price"]) for item in items), 2)
    output: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "source": "MaaTA",
        "run_id": run_id,
        "updated_at": updated_at,
        "scan_started_at": started_at,
        "scan_status": status,
        "stop_reason": stop_reason,
        "page_count": len(page_outputs),
        "item_count": len(items),
        "total_price": total,
        "summary": (
            f"购物车有价 {len(items)} 件，失效或缺货 {len(unavailable)} 件，标价合计 ¥{total:.2f}，"
            f"扫描 {len(page_outputs)} 页（{stop_reason}）"
        ),
        "items": items,
        "unavailable_count": len(unavailable),
        "unavailable_items": unavailable,
    }
    debug: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "updated_at": updated_at,
        "scan_status": status,
        "stop_reason": stop_reason,
        "screencaps": list(screenshot_names or []),
        "pages": page_outputs,
    }
    return output, debug


def append_history(history_path: Path | None, output: dict[str, Any]) -> None:
    if history_path is None:
        return
    record = {
        "run_id": output["run_id"],
        "recorded_at": output["updated_at"],
        "stop_reason": output["stop_reason"],
        "page_count": output["page_count"],
        "cart_count": output.get("cart_count"),
        "unavailable_count": output["unavailable_count"],
        "item_count": output["item_count"],
        "total_price": output["total_price"],
        "items": [
            {
                "product_name": item.get("product_name"),
                "sku": item.get("sku"),
                "category": item.get("category"),
                "price": item.get("price"),
                "shop_name": item.get("shop_name"),
            }
            for item in output["items"]
        ],
    }
    try:
        history_path.parent.mkdir(parents=True, exist_ok=True)
        with history_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        raise OSError(f"无法写入历史记录 {history_path}: {exc}") from exc


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def emit(
    args: argparse.Namespace,
    state: dict[str, Any],
    pages: list[dict[str, Any]],
    status: str,
) -> dict[str, Any]:
    names = [path.name for path in collect_new_screenshots(args.screencap_dir, state)]
    output, debug = build_outputs(pages, state, status, names)
    write_json(args.output, output)
    if args.debug is not None:
        try:
            write_json(args.debug, debug)
        except OSError as exc:
            print(f"cannot write debug output {args.debug}: {exc}", file=sys.stderr)
    return output


def main() -> int:
    args = parse_args()
    now = utc_timestamp()

    if args.clear:
        try:
            log_offset = args.log.stat().st_size if args.log.exists() else 0
        except OSError:
            log_offset = 0
        state = {
            "run_id": run_id_from(now),
            "started_at": now,
            "started_at_epoch": datetime.now(timezone.utc).timestamp(),
            "log_offset": log_offset,
            "max_pages": args.max_pages,
            "screencap_baseline": screencap_names(args.screencap_dir),
        }
        if args.state is not None:
            write_json(args.state, state)
        emit(args, state, [], "running")
        return 0

    state = read_state(args.state, now)
    if args.max_pages and not state.get("max_pages"):
        state["max_pages"] = args.max_pages

    pages = read_pages(args.log, int(state.get("log_offset") or 0))

    if args.finalize:
        if not pages:
            print("未读到购物车页面，无法生成完整快照", file=sys.stderr)
            return 1
        output = emit(args, state, pages, "completed")
        append_history(args.history, output)
        if args.state is not None:
            state["finished_at"] = output["updated_at"]
            state["status"] = "completed"
            try:
                write_json(args.state, state)
            except OSError:
                pass
        return 0

    emit(args, state, pages, "running")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
