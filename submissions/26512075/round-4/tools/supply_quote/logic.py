import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

import httpx


SKU = re.compile(r"(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])", re.I)
QUANTITY = re.compile(r"(?<![\w.+-])([+-]?\d+(?:\.\d+)?)\s*(?:개|포|팩|박스|세트|병)(?!입)")
HELP = "‘입고 견적 상품명 또는 SKU 1개’ 형식으로 상품 하나와 수량(1~20)을 알려주세요."
KST = timezone(timedelta(hours=9))


def matches(text, catalog):
    skus = {sku.lower() for sku in SKU.findall(text)}
    if skus:
        return [item for item in catalog if item["sku"].lower() in skus]
    # Keep the product words in "카탈로그에서 <상품>을 찾아서, SKU와 1개 도매 견적을 알려줘".
    query = re.split(r"카탈로그\s*에서", text)[-1]
    query = re.split(r"찾아|알려|지금은|견적만", query)[0]
    query = QUANTITY.sub(" ", query)
    query = re.sub(r"(?:입고|도매|매입)\s*견적(?:을|만)?|\bsku[와를는]?|조회|부탁", " ", query, flags=re.I)
    words = [re.sub(r"[을를]$", "", w) for w in re.findall(r"[가-힣a-z0-9.]+", query.lower().strip(" ."))]
    words = [w for w in words if w and w not in ("입고", "도매", "시장", "상품", "상점", "쪽에서")]
    if not words:
        return []
    result = []
    for item in catalog:
        name = "".join(item["name"].lower().split())
        # Catalog titles can name oxygen bleach by its ingredient.
        if "과탄산소다" in name:
            name += "산소계"
        if all((re.search(r"(?<![\d.])" + re.escape(w) + r"(?!\d)", name) if w[0].isdigit() else w in name)
               for w in words):
            result.append(item)
    return result



import math
import sqlite3
import uuid
from contextlib import closing

DB = "supply_quote_queue.sqlite3"


def get_catalog(client, market):
    response = client.get(market + "/api/catalog")
    response.raise_for_status()
    rows = response.json()
    if isinstance(rows, dict):
        rows = rows.get("items", rows.get("catalog"))
    if not isinstance(rows, list):
        raise ValueError("invalid market catalog")
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get("sku"), str)
            and isinstance(row.get("name"), str)]


def request_quote(client, kit, sku, qty):
    r = client.post(kit.market.rstrip("/") + "/api/supply", headers={"Authorization": "Bearer " + kit.token("shop")},
                    json={"sku": sku, "qty": qty})
    try:
        body = r.json()
    except ValueError:
        body = None
    return r.status_code, body


def opens_at(status, quote):
    when = quote.get("opens_at") if isinstance(quote, dict) else None
    if status == 429 and type(when) in (float, int) and time.time() < when < 4102444800:
        return math.ceil(when)
    return None


def format_result(name, sku, qty, status, quote):
    label = f"{name} ({sku}) {qty}개"
    if status != 402 or not isinstance(quote, dict):
        return f"{label} · 도매 견적을 받지 못했습니다 (시장 응답 {status})."
    units, total = quote.get("units"), quote.get("total")
    if (type(total) is not int or total <= 0 or not isinstance(units, list) or len(units) != qty
            or any(not isinstance(u, dict) or u.get("sku") != sku for u in units)):
        return f"{label} · 견적의 SKU·수량·총액을 확인할 수 없습니다."
    reply = f"{label} · 도매 견적 총액 {total:,} credits. 견적 조회만 완료했습니다."
    if qty <= 3 and total <= 50000 and SKU.fullmatch(sku):
        reply += (f"\n이 총액 이내로 실제 매입하려면 상점 미니앱에 다음 줄을 보내세요."
                  f"\n입고 예약 {sku} {qty}개 총액상한 {total}")
    return reply


def chat(text, user, kit, db, client):
    text = unicodedata.normalize("NFKC", text)
    quantities = QUANTITY.findall(text)
    if (len(quantities) != 1 or not quantities[0].isdigit() or not 1 <= int(quantities[0]) <= 20
            or len({s.lower() for s in SKU.findall(text)}) > 1):
        return {"reply": HELP}
    qty = int(quantities[0])
    candidates = matches(text, get_catalog(client, kit.market.rstrip("/")))
    if not candidates:
        return {"reply": "시장 카탈로그에서 일치하는 상품을 찾지 못했습니다. " + HELP}
    if len(candidates) > 1:
        choices = "\n".join(f"{x['sku']} · {x['name']}" for x in candidates[:5])
        return {"reply": f"상품이 여러 개입니다. 원하는 SKU로 ‘입고 견적 SKU {qty}개’를 보내주세요.\n{choices}"}
    return queue_quote(candidates[0], qty, user, kit, db, client)


def queue_quote(item, qty, user, kit, db, client):
    sku, name = item["sku"], item["name"]
    key = (kit.market, kit.name, user, sku, qty)
    row = db.execute("SELECT id FROM requests WHERE market=? AND shop=? AND user=? AND sku=? AND qty=?", key).fetchone()
    if row:
        return {"queued": row["id"], "reply": f"{name} ({sku}) {qty}개 · 이미 대기 중인 견적입니다. 결과를 이 채팅에 알려드리겠습니다."}
    status, quote = request_quote(client, kit, sku, qty)
    due = opens_at(status, quote)
    if due is None:
        return {"reply": format_result(name, sku, qty, status, quote)}
    with db:
        db.execute("""INSERT INTO requests (id, market, shop, user, sku, qty, name, due)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(market,shop,user,sku,qty) DO NOTHING""",
                   (uuid.uuid4().hex, *key, name, due))
        row = db.execute("SELECT id FROM requests WHERE market=? AND shop=? AND user=? AND sku=? AND qty=?", key).fetchone()
    when = datetime.fromtimestamp(due, KST).strftime("%m/%d %H:%M:%S")
    return {"queued": row["id"], "reply": f"{name} ({sku}) {qty}개 · 다음 개장 {when} (한국시간)에 도매 견적을 다시 조회해 이 채팅에 알려드리겠습니다."}


def poll(db, client, kit):
    scope = (kit.market, kit.name)
    now = time.time()
    with db:
        db.execute("BEGIN IMMEDIATE")
        ready = db.execute("SELECT id,message,user FROM requests WHERE market=? AND shop=? AND message IS NOT NULL ORDER BY due LIMIT 1", scope).fetchone()
        if ready:
            return {"notice": dict(ready)}
        row = db.execute("SELECT * FROM requests WHERE market=? AND shop=? ORDER BY due LIMIT 1", scope).fetchone()
        if row is None or row["due"] > now:
            return {"wait": min(60, max(1, row["due"] - now)) if row else 60}
        lease = uuid.uuid4().hex
        db.execute("UPDATE requests SET lease=?, due=? WHERE id=?", (lease, now + 90, row["id"]))
    try:
        status, quote = request_quote(client, kit, row["sku"], row["qty"])
        due = opens_at(status, quote)
        if due is None and (status in (401, 429) or status >= 500):
            due = time.time() + 30
    except (httpx.HTTPError, PermissionError):
        status, quote, due = 503, None, time.time() + 30
    msg = None if due else format_result(row["name"], row["sku"], row["qty"], status, quote)
    with db:
        db.execute("UPDATE requests SET lease=NULL, due=?, message=? WHERE id=? AND lease=?",
                   (due or time.time(), msg, row["id"], lease))
    return {"wait": 0}


def run(args, kit):
    mode = args.get("mode", "quote")
    with httpx.Client(timeout=15) as client:
        if mode not in ("quote", "chat", "poll", "ack"):
            raise ValueError("invalid quote mode")
        if mode == "quote":
            sku, qty = args.get("sku"), args.get("qty")
            if not isinstance(sku, str) or not SKU.fullmatch(sku) or type(qty) is not int or not 1 <= qty <= 20:
                raise ValueError("견적에는 카탈로그 SKU 하나와 1~20 사이의 정수 수량이 필요합니다.")
            found = [item for item in get_catalog(client, kit.market.rstrip("/")) if item["sku"].lower() == sku.lower()]
            if len(found) != 1:
                return {"error": "카탈로그에서 SKU를 특정할 수 없습니다. 상품을 다시 확인해 주세요."}
            if "user" not in args:
                status, quote = request_quote(client, kit, found[0]["sku"], qty)
                return {"catalog": found, "status": status, "quote": quote}
            user = args["user"]
            if not isinstance(user, str) or not 1 <= len(user) <= 40:
                raise ValueError("invalid quote conversation")
        with closing(sqlite3.connect(DB, timeout=5, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, market TEXT NOT NULL, shop TEXT NOT NULL, user TEXT NOT NULL,
                sku TEXT NOT NULL, qty INTEGER NOT NULL, name TEXT NOT NULL, due REAL NOT NULL,
                lease TEXT, message TEXT, UNIQUE(market,shop,user,sku,qty))""")
            if mode == "quote":
                return queue_quote(found[0], qty, user, kit, db, client)
            if mode == "chat":
                text, user = args.get("text"), args.get("user", "guest")
                if not isinstance(text, str) or not isinstance(user, str) or not user:
                    raise ValueError("invalid chat request")
                return chat(text[:2000], user[:40], kit, db, client)
            if mode == "poll":
                return poll(db, client, kit)
            with db:
                db.execute("DELETE FROM requests WHERE id=? AND market=? AND shop=? AND message IS NOT NULL",
                           (args.get("id"), kit.market, kit.name))
            return {"ack": True}
