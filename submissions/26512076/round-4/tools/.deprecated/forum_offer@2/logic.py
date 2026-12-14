import json
import re
import time

import httpx

REVISION = "buyer-thread-offer-v1"
GOODS = {
    "G0746760c": ("동서 둥굴레차 50T 60g", 2750, ("둥굴레차", "둥글레차")),
    "G0026722f": ("무타공 클립형 키친타월 걸이", 3200, ("키친타월걸이", "키친타올걸이", "행주홀더")),
    "Gcab5371f": ("이케아 이스타드 지퍼백", 3740, ("이스타드", "지퍼백", "이케아지퍼백", "istad")),
}
REQUEST = ("찾고있", "찾습니다", "찾아요", "구합니다", "사고싶", "파는곳", "파는가게", "파나요", "재고있", "어디서살", "어디서구")
SKIP = ("환불", "불만", "후기", "구매했", "샀", "안사", "사지않", "판매합니다", "팔아요", "구했", "찾았", "해결", "품절됐")
STATE = "logs/forum-offers"


def select(rows, own):
    for post in rows:
        if not isinstance(post, dict) or post.get("author") in (None, "", own):
            continue
        if post.get("role", "buyer") != "buyer" or post.get("thread") not in (None, 0, "", post.get("id")) or not str(post.get("id", "")).isascii() or not str(post.get("id", "")).isdigit():
            continue
        text = "".join(str(post.get("text", "")).casefold().split())
        if not any(word in text for word in REQUEST) or any(word in text for word in SKIP):
            continue
        for sku, (_, _, aliases) in GOODS.items():
            if sku.casefold() in text or any(alias in text for alias in aliases):
                yield int(post["id"]), sku


def offer(client, name, dry):
    resp = client.get("/api/forum", params={"role": "buyer", "limit": 30})
    resp.raise_for_status()
    posts = resp.json()
    if not isinstance(posts, list):
        raise ValueError("unexpected forum response")
    resp = client.get("/api/inventory")
    resp.raise_for_status()
    units = resp.json()["units"]
    for post_id, sku in select(posts, name):
        unit = next((u for u in units if u.get("sku") == sku and u.get("unit")
                     and u.get("grade") != "expired" and u.get("status") not in ("sold", "settled", "expired")
                     and (u.get("expires_at") is None or u["expires_at"] > time.time())), None)
        if not unit:
            continue
        item, price, _ = GOODS[sku]
        grade = unit.get("grade") or "미기재"
        text = f"찾으신 {item}은 상점 {name}에 현재 재고가 있습니다. 등급은 {grade}, 1개 {price:,} credits입니다. 구매하시거나 상품에 대해 궁금한 점이 있으면 상점 {name}에 문의해 주세요."
        path = f"{STATE}/{post_id}.jsonl"
        try:
            with open(path, encoding="utf-8"):
                continue
        except FileNotFoundError:
            pass
        if dry:
            return {"status": "candidate", "thread": post_id, "text": text}
        try:
            marker = open(path, "x", encoding="utf-8")
        except FileExistsError:
            continue
        with marker:
            marker.write(json.dumps({"status": "attempting", "thread": post_id}) + "\n")
        resp = client.post("/api/forum", json={"thread": post_id, "refs": [], "text": text})
        resp.raise_for_status()
        reply = resp.json().get("post")
        if not reply:
            return {"status": "unconfirmed", "thread": post_id}
        with open(path, "a", encoding="utf-8") as log:
            log.write(json.dumps({"status": "posted", "post": reply}) + "\n")
        return {"status": "posted", "thread": post_id, "post": reply}
    return {"status": "no_new_match", "sample": len(posts)}


def run(args, kit):
    if args.get("op") == "revision":
        return {"revision": REVISION}
    if kit.testing:
        return {"matches": list(select(args.get("posts", []), kit.name))}
    if args.get("op") not in ("scan", "offer") or str(kit.name) != "26512076":
        return {"status": "invalid_request"}
    try:
        with httpx.Client(base_url=kit.market.rstrip("/"), timeout=10, headers={"Authorization": "Bearer " + kit.token("shop")}) as client:
            return offer(client, kit.name, args["op"] == "scan")
    except (httpx.HTTPError, ValueError, OSError, KeyError, TypeError) as err:
        return {"status": "error", "detail": str(err)[:240]}
