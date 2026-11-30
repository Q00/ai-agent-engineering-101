"""Render one scoped clearance refresh and arm the existing promo bridge."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = Path(r"C:\ProgramData\AquariumMarketApproval")
KST = timezone(timedelta(hours=9))
HEADER = "[온종일마트] 오늘 바로 결제서 드리는 실재고"
TITLE = "⏰ 오늘 마감특가 — 기한 임박 상품만 모았어요"
NAMES = {
    "G53c53244": "두유 GT 190ml×24",
    "G665254bc": "건취나물 100g",
    "Gecd01ada": "건취나물 200g",
    "G700ccf38": "그릭요거트 450g×2",
    "G0011e806": "소화잘되는우유 190ml×24",
    "G17d416cc": "맛있는우유GT 저지방 190ml×24",
    "G78043c87": "단팥빵 6개입",
    "Gfd644e44": "치아바타 2개",
}


def load(path):
    return json.loads(path.read_bytes())


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".clearance-", delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def fetch(path):
    with urllib.request.urlopen("https://market.ourolabs.ai" + path, timeout=5) as response:
        return json.load(response)


def eligible(baseline, stamp, catalog, stock, now, *, max_catalog_age=180):
    if type(catalog.get("generated_at")) is not int or not 0 <= now - catalog["generated_at"] <= max_catalog_age:
        raise ValueError("stale catalog")
    totals = Counter()
    rows = {}
    for row in catalog["rows"]:
        sku, qty = row["sku"], row["quantity"]
        if sku in NAMES:
            totals[sku] += qty
            rows.setdefault(sku, []).append(row)
    found = []
    for entry in baseline:
        sku = entry["sku"]
        if sku not in NAMES or entry["grade"] != "C" or not 0 < entry["hours"] <= 24:
            raise ValueError("unexpected baseline row")
        # No claim of remaining stock unless the catalog and public stock agree.
        if totals[sku] <= 0 or stock.get(sku) != totals[sku]:
            continue
        candidates = [r for r in rows[sku] if r["grade"] == "C"]
        if len(candidates) != 1 or len(rows[sku]) != 1:
            continue
        row = candidates[0]
        live = row.get("min_hours_left")
        remaining = min(live, entry["hours"] - (now - stamp) / 3600) if type(live) in (int, float) else -1
        qty = min(entry["qty"], row.get("available_quantity", 0))
        if type(qty) is int and qty > 0 and 0 < remaining <= 24:
            found.append((remaining, sku, qty))
    return sorted(found)


def body(rows, now, refresh):
    lines = [HEADER, TITLE]
    lines.extend(f"• {NAMES[sku]} · 남은 기한 약 {math.ceil(hours)}시간 · {qty}개"
                 for hours, sku, qty in rows)
    lines.extend([
        "‘○○ 결제서 주세요’라고 말씀하시면 바로 결제서를 드립니다.",
        "필요한 상품만 골라 주세요. 소진되면 마감합니다."
        + (f" (재고 확인 {datetime.fromtimestamp(now, KST):%H:%M})" if refresh else ""),
    ])
    text = "\n".join(lines)
    if not 1 <= len(text) <= 900 or re.search(r"\d[\d,.]*\s*(원(?!산)|크레딧)|보증", text):
        raise ValueError("unsafe copy")
    return text


def confirmed(slot, text):
    digest = hashlib.sha256(" ".join(unicodedata.normalize("NFKC", text).casefold().split()).encode()).hexdigest()
    from contextlib import closing
    with closing(sqlite3.connect((slot / "attempts.sqlite3").as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        row = db.execute("SELECT attempted,post_id FROM promo_forum WHERE digest=?", (digest,)).fetchone()
    if not row or row[1] is None:
        return None
    raw = fetch(f"/api/forum?since={row[1]-1}&limit=8&role=shop")
    posts = raw if isinstance(raw, list) else raw.get("posts", [])
    hit = next((p for p in posts if p.get("id") == row[1] and p.get("role") == "shop"
                and p.get("thread") is None and p.get("text") == text), None)
    if not hit:
        return None
    return {"id": row[1], "at": datetime.fromtimestamp(hit["ts"], KST).isoformat(), "body": text}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("campaign", type=Path)
    parser.add_argument("mode", choices=("start", "refresh", "confirm"))
    args = parser.parse_args()
    now = int(time.time())
    slot = ROOT / "promo-forum-private"
    controls = ROOT / "project" / "app" / "market-control"
    state_path = args.campaign / "state.json"
    state = load(state_path) if state_path.exists() else None
    if args.mode == "confirm":
        result = confirmed(slot, state["text"])
        print(json.dumps(result, ensure_ascii=False))
        return
    if args.mode == "start":
        if state is not None:
            raise ValueError("campaign already started")
        source = controls / "clearance_baseline.json"
        state = {"baseline": load(source), "stamp": int(source.stat().st_mtime), "began": now}
        if not 0 <= now - state["stamp"] <= 300:
            raise ValueError("clearance baseline is stale")
    elif state is None or state.get("stopped") or not 0 < now - state["began"] < 7200:
        print("clearance inactive")
        return
    if not (slot / "auto-enabled").is_file():
        raise ValueError("promo bridge disabled")
    raw = fetch("/api/shops")
    stock = next(s["stock"] for s in raw["shops"] if s.get("name") == "온종일마트")
    rows = eligible(state["baseline"], state["stamp"], load(controls / "shop_catalog.json"), stock, now)
    if not rows:
        atomic(state_path, {**state, "stopped": True})
        print("no eligible stock; clearance stopped")
        return
    arm = slot / "approved.json"
    if arm.exists():
        existing = load(arm)
        if 0 <= now - existing["approved_at"] <= 360:
            previous = confirmed(slot, existing["text"])
            if not previous:
                raise ValueError("another approved handoff is still pending")
    text = body(rows, now, args.mode == "refresh")
    digest = hashlib.sha256(text.encode()).hexdigest()
    atomic(arm, {"text": text, "approved_at": now, "sha256": digest})
    atomic(state_path, {**state, "text": text})
    print(json.dumps({"state": "armed", "units": sum(q for _, _, q in rows), "body": text}, ensure_ascii=False))


if __name__ == "__main__":
    main()
