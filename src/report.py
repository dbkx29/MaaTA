"""Render the local, self-contained price and coin report. No ADB or web server."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

ASSETS = Path(__file__).resolve().parent / "dashboard"
ROOT = ASSETS.parent.parent


def _read(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _lines(path):
    if not path.exists():
        return
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                # Another process may still be appending its last record.
                continue
            if isinstance(row, dict):
                yield row


def _key(item):
    return tuple(
        "".join((item.get(k) or "").split()).casefold()
        for k in ("product_name", "sku", "shop_name")
    )


def cart_data(folder):
    snapshot = _read(folder / "cart_items.json")
    if snapshot.get("scan_status") != "completed":
        return {"items": [], "scans": 0}
    products = snapshot["items"] + snapshot.get("unavailable_items", [])
    counts = Counter(map(_key, products))
    series = {k: [] for k, count in counts.items() if count == 1}
    scans = 0
    # Only compare a unique product + variant + shop. Ambiguous OCR matches
    # have no inferred trend, even when the two displayed prices are equal.
    for entry in _lines(folder / "price_history.jsonl"):
        if entry.get("run_id") == snapshot["run_id"]:
            break
        at = entry.get("recorded_at")
        if not at or at > snapshot["updated_at"]:
            continue
        scans += 1
        rows = entry.get("items", [])
        frequencies = Counter(map(_key, rows))
        for item in rows:
            key = _key(item)
            if (
                key in series
                and frequencies[key] == 1
                and item.get("price") is not None
            ):
                series[key].append([at, item["price"]])
    result = []
    for item in products:
        points = series.get(_key(item), []).copy()
        if item.get("price") is not None:
            points.append([snapshot["updated_at"], item["price"]])
        result.append(
            {
                "name": item.get("product_name"),
                "sku": item.get("sku"),
                "shop": item.get("shop_name"),
                "price": item.get("price"),
                "raw": item.get("price_text"),
                "page": item.get("page"),
                "points": points,
            }
        )
    return {
        "items": result,
        "scans": scans + 1,
        "at": snapshot["updated_at"],
        "total": snapshot["total_price"],
        "pages": snapshot["page_count"],
    }


def coin_data(folder):
    events = [
        e
        for e in _lines(folder / "coin_history.jsonl")
        if e.get("at") and isinstance(e.get("balance"), int)
    ]
    sign = _read(folder / "coin_sign.json")
    tasks = _read(folder / "coin_tasks.json")
    # Allow reports created before the balance journal was introduced.
    if not events:
        for run in (sign, tasks):
            label = "签到检查" if run is sign else "浏览任务"
            for when, suffix in (("started_at", "before"), ("updated_at", "after")):
                amount = run.get("balance_" + suffix)
                if amount is not None and run.get(when):
                    events.append(
                        {
                            "at": run[when],
                            "balance": amount,
                            "title": label,
                            "progress": run.get("progress_" + suffix),
                            "target": run.get("progress_target"),
                        }
                    )
    events.sort(key=lambda e: e["at"])
    return {
        "events": events,
        "sign": sign.get("sign_in"),
        "signAt": sign.get("updated_at"),
        "status": tasks.get("status"),
        "reason": tasks.get("reason"),
    }


def render(root=ROOT):
    folder = root / "data"
    folder.mkdir(parents=True, exist_ok=True)
    bag = _read(folder / "lucky_bag.json")
    payload = {
        "cart": cart_data(folder),
        "coins": coin_data(folder),
        "bag": {k: bag.get(k) for k in ("status", "message", "updated_at")}
        if isinstance(bag, dict)
        else {},
    }
    page = (ASSETS / "index.html").read_text(encoding="utf-8")
    page = page.replace(
        "/* STYLE */", (ASSETS / "style.css").read_text(encoding="utf-8")
    )
    page = page.replace("/* SCRIPT */", (ASSETS / "app.js").read_text(encoding="utf-8"))
    # Product names and store text come from OCR, never from trusted markup.
    data = json.dumps(
        payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    page = page.replace("<!-- DATA -->", data.replace("<", "\\u003c"))
    target = folder / "dashboard.html"
    handle = NamedTemporaryFile("w", encoding="utf-8", dir=folder, delete=False)
    tmp = Path(handle.name)
    try:
        with handle:
            handle.write(page)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


def refresh(root=ROOT):
    try:
        render(root)
    except (OSError, TypeError, ValueError, KeyError) as exc:
        print(f"看板未能更新，原始记录已保留。{exc}", file=sys.stderr)


def show(open_browser=True):
    path = render()
    print(f"本地看板已生成 {path}", flush=True)
    if not open_browser:
        return
    if sys.platform == "win32":
        os.startfile(str(path))
    elif (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")) and shutil.which(
        "xdg-open"
    ):
        subprocess.run(["xdg-open", str(path)], check=True, timeout=20)


def main():
    parser = argparse.ArgumentParser(description="生成并打开 MaaTA 本地看板")
    parser.add_argument("--no-open", action="store_true", help="只生成 HTML 文件")
    args = parser.parse_args()
    show(open_browser=not args.no_open)


if __name__ == "__main__":
    main()
