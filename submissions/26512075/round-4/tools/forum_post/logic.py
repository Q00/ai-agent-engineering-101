import hashlib
import re
import sqlite3
import time
import unicodedata
from contextlib import closing

import httpx

DB = "forum_posts.sqlite3"
SKU = re.compile(r"(?<![a-z0-9])G[0-9a-f]{8}(?![a-z0-9])", re.I)


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def recent_post(client, market, shop, sku, text, thread, known):
    response = client.get(market + "/api/forum", params={"limit": 100})
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list):
        raise ValueError("invalid forum page")
    if isinstance(known, str) and re.fullmatch(r"#?[1-9][0-9]{0,17}", known):
        known = int(known.lstrip("#"))
    if known is not None:
        if type(known) is not int or known < 1:
            raise ValueError("invalid previous post ID")
        r = client.get(market + "/api/forum", params={"since": known - 1, "limit": 1})
        r.raise_for_status()
        rows.extend(row for row in r.json() if row.get("id") == known)
    matches = []
    for row in rows:
        if not isinstance(row, dict) or row.get("author") != shop or row.get("role") != "shop":
            continue
        if thread is not None and row.get("thread") != thread:
            continue
        body = row.get("text", "")
        if type(row.get("id")) is int and (normalize(body) == normalize(text) or
                sku and sku.casefold() in {s.casefold() for s in SKU.findall(body)}):
            matches.append(row["id"])
    return max(matches, default=0)


def check_stock(client, market, headers, sku, grade, qty):
    r = client.get(market + "/api/inventory", headers=headers)
    r.raise_for_status()
    units = r.json()["units"]
    if not isinstance(units, list):
        raise ValueError("invalid shop inventory")
    return sum(1 for u in units if u.get("sku") == sku and u.get("grade") in ("A", "B", "C")
               and (not grade or grade == u["grade"])
               and (u.get("expires_at") is None or u["expires_at"] > time.time())) >= qty


def run(args, kit):
    mode = args.get("mode", "prepare")
    if mode not in ("prepare", "publish", "decline"):
        raise ValueError("unknown mode")
    text = args.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        raise ValueError("invalid text")
    thread = args.get("thread")
    if thread is not None and (type(thread) is not int or thread < 1):
        raise ValueError("invalid thread")
    skus = set(s.upper() for s in SKU.findall(text))
    sku = args.get("sku")
    if not sku and len(skus) == 1:
        sku = next(iter(skus))
    if sku:
        if not isinstance(sku, str) or not SKU.fullmatch(sku) or skus != {sku.upper()}:
            raise ValueError("draft must name exactly its verified SKU")
        sku = "G" + sku[1:].lower()
    elif skus:
        raise ValueError("select one product for this post")
    grade, qty = args.get("grade"), args.get("qty", 1)
    if (grade is not None and grade not in ("A", "B", "C")) or type(qty) is not int or qty < 1:
        raise ValueError("invalid grade or qty")
    key = args.get("request_id")
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("operator request_id required")
    market = kit.market.rstrip("/")
    scope = (market, kit.address("shop").lower())
    topic = str(thread or 0) + "/" + (sku or normalize(text))
    digest = hashlib.sha256(repr((text, thread, sku, grade, qty)).encode()).hexdigest()
    with closing(sqlite3.connect(DB, uri=True, isolation_level=None)) as db, httpx.Client(timeout=10) as client:
        db.execute("""CREATE TABLE IF NOT EXISTS posts (market TEXT, wallet TEXT, request TEXT, topic TEXT,
                   digest TEXT, state TEXT, post INTEGER, PRIMARY KEY(market,wallet,request))""")
        # Serialize claims; commit the intent before making a potentially irreversible POST.
        db.execute("BEGIN IMMEDIATE")
        record = db.execute("SELECT state,post,digest FROM posts WHERE market=? AND wallet=? AND request=?",
                            (*scope, key)).fetchone()
        if record:
            if digest != record[2]:
                return {"state": "request_reused", "post": record[1]}
            return {"state": record[0], "post": record[1]}
        rows = db.execute("SELECT state, post FROM posts WHERE market=? AND wallet=? AND topic=?",
                          (*scope, topic)).fetchall()
        if any(state == "uncertain" for state, _ in rows):
            return {"state": "uncertain", "detail": "조회로 게시 결과를 먼저 확인해 주세요."}
        previous = max((post for state, post in rows if state == "posted"), default=0)
        previous = max(previous, recent_post(client, market, kit.name, sku, text, thread, args.get("post_id")))
        if mode == "prepare":
            return {"state": "duplicate" if previous else "ready", "post": previous or None}
        if mode == "decline":
            db.execute("INSERT INTO posts VALUES (?,?,?,?,?,'declined',?)", (*scope, key, topic, digest, previous))
            db.commit()
            return {"state": "declined", "post": previous or None}
        # The host binds confirmation to the previously displayed post, draft and request.
        if previous != args.get("approved_previous", 0):
            return {"state": "duplicate", "post": previous or None}
        headers = {"Authorization": "Bearer " + kit.token("shop")}
        if sku and not check_stock(client, market, headers, sku, grade, qty):
            return {"state": "insufficient_stock"}
        db.execute("INSERT INTO posts VALUES (?,?,?,?,?,'uncertain',NULL)", (*scope, key, topic, digest))
        db.commit()
        body = {"text": text}
        if thread is not None:
            body["thread"] = thread
        try:
            response = client.post(market + "/api/forum", headers=headers, json=body)
            if 400 <= response.status_code < 500:
                state, post = "rejected", None
            elif response.is_success and type(response.json().get("post")) is int and response.json()["post"] > 0:
                state, post = "posted", response.json()["post"]
            else:
                return {"state": "uncertain", "status": response.status_code}
        except (httpx.HTTPError, ValueError, AttributeError):
            return {"state": "uncertain"}
        db.execute("UPDATE posts SET state=?,post=? WHERE market=? AND wallet=? AND request=?",
                   (state, post, *scope, key))
        return {"state": state, "status": response.status_code, "post": post}
