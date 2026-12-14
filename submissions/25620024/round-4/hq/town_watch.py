#!/usr/bin/env python3
"""town_watch.py: who is in town right now and what they are thinking of buying (diagnosis 27, 11-29). Code only.

/api/village lists the 100 customers in town with one sentence of what is on their mind. The forum tells us what
customers missed an hour ago; this tells us what they came for now. Per product family (review_team's words):
people_now, whether we hold it, how many of them bought from us before -> hq/town_now.json. Counts only: no name and
no sentence of a customer is kept or posted. Also scores our own forum posts (hq/post_stats.jsonl): customers who asked
us for a family named in the post's first line within 15 minutes of it. Called from hq/lifeline.py every 5 minutes.
"""
import json, time, urllib.request
from pathlib import Path

import review_team


def now_in_town(root, market, now):
    with urllib.request.urlopen(urllib.request.Request(f"{market}/api/village", headers={"user-agent": "amazone-hq-town"}), timeout=20) as r: v = json.load(r)
    try: shelf = " ".join(str(x.get("name")) for x in json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", []))
    except (OSError, ValueError): shelf = ""
    try: buyers = set(json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("buyers") or {})
    except (OSError, ValueError): buyers = set()
    fam = {}
    for p in v.get("in_town") or []:
        text = review_team.NOT_IT.sub("", str(p.get("thinking") or ""))
        for f in {f for w, f in review_team.WORDS if w in text}:
            x = fam.setdefault(f, {"family": f, "people_now": 0, "our_past_buyers": 0, "in_stock_here": f in shelf})
            x["people_now"] += 1
            if p.get("name") in buyers: x["our_past_buyers"] += 1
    out = {"updated": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "in_town": len(v.get("in_town") or []),
           "wanting_to_come": v.get("wanting_to_come"), "market_day": v.get("market_day"), "payday": v.get("payday"), "part": v.get("part"),
           "by": "hq/town_watch.py: counts from the customers in town (/api/village thinking), no names kept",
           "families": sorted(fam.values(), key=lambda x: -x["people_now"])}
    (root / "hq" / "town_now.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def post_stats(root, now, market="https://market.ourolabs.ai"):
    """One line per forum post of ours, 15 minutes after it: the customers who came and asked for what its first line named."""
    sp = root / "hq" / "post_stats.jsonl"
    try: done = {json.loads(l)["ts"] for l in sp.read_text(encoding="utf-8").splitlines()}
    except (OSError, ValueError, KeyError): done = set()
    rows = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-600:] if '"forum_post"' in l]
    posts = [r for r in rows if r.get("type") == "forum_post" and now - 6 * 3600 < float(r["ts"]) < now - 900 and int(float(r["ts"])) not in done]
    if not posts: return
    visits = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-400:]]
    visits = [v for v in visits if v.get("from") not in ("운영자-점검", "test", "golden")]
    with open(sp, "a", encoding="utf-8") as f:
        for p in posts:
            t, head = float(p["ts"]), str(p.get("text") or "").split("\n")[0]
            fams = sorted({fm for w, fm in review_team.WORDS if w in head[:160]})
            after = [v for v in visits if t < v.get("ts", 0) < t + 900]
            # A customer's screen holds about the seven newest shop posts (diagnosis 30: 1,300 characters in all). Was ours
            # still among them two minutes on? = fewer than seven shop posts after it in those two minutes.
            newer = None
            try:
                pid = (p.get("post") or {}).get("post")
                with urllib.request.urlopen(urllib.request.Request(f"{market}/api/forum?since={int(pid)}&limit=100", headers={"user-agent": "amazone-hq-town"}), timeout=20) as r: rows2 = json.load(r)
                newer = sum(1 for x in rows2 if x.get("role") != "buyer" and not x.get("thread") and x.get("id") != pid and x.get("ts", 0) <= t + 120)
            except Exception: pass
            f.write(json.dumps({"ts": int(t), "at": time.strftime("%m-%d %H:%M", time.gmtime(t + 9 * 3600)), "head_chars": len(head), "named_post": "님," in head[:12],
                                "families": fams, "visits_15m": len(after), "asked_15m": sum(1 for v in after if any(fm in str(v.get("text", "")) for fm in fams)),
                                "quoted_15m": sum(1 for v in after if v.get("result") == "quoted"),
                                "shop_posts_after_2m": newer, "in_newest7_at_2m": None if newer is None else newer < 7, "by": p.get("by") or "manager", "head": head[:160]}, ensure_ascii=False) + "\n")


def post_bell(root, now, app="http://127.0.0.1:8800"):
    """The shelf post is how customers find us (they read the first 160 characters of the newest shop posts) and the branch
    manager answered single customers instead: one shelf post in 12 hours (11-28). When the last shelf post is 15 minutes
    old the manager is told so, in the channel the supply bell uses. At most one call in 15 minutes; code, no model here."""
    sp = root / "hq" / "post_bell.json"
    try: st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    rows = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-400:] if '"forum_post"' in l]
    shelf = [float(r["ts"]) for r in rows if "아마-ZONE 재고" in str(r.get("text"))[:40]]
    last = max(shelf, default=0)
    if now - last < 900 or now - st.get("rung", 0) < 900: return False
    sp.write_text(json.dumps({"rung": int(now), "last_shelf_post": int(last)}), encoding="utf-8")
    text = (f"[본사 알림] 재고 글을 올릴 시간입니다(마지막 재고 글 {'없음' if not last else str(int((now - last) / 60)) + '분 전'}). "
            '지금 forumpost {"op":"shelf"} 하나만 부르세요. 도구가 실제 재고로 글을 만들어 올립니다(text를 옮겨 적지 않습니다). '
            "결과가 status 429이면 body.wait 초만큼 sleep한 뒤 같은 호출을 한 번 더 하세요. 손님 답글(lead)은 그다음입니다.")
    key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(app + "/api/chat", data=json.dumps({"user": "본사-홍보", "text": text}).encode(),
                                 headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
    try: urllib.request.urlopen(req, timeout=100).read()
    except Exception as e: print(f"[town_watch] post bell chat failed: {type(e).__name__}: {str(e)[:120]}")
    return True


def post_timer(root, market, name, now):
    """The shelf post every five minutes, by code (owner 11-29). The kit holds the shop's token, so HQ does not post: it
    writes a ticket (hq/post_ticket.json) and sends the shop its own A2A message carrying it; shopagent checks the ticket
    and publishes (deskops.publish_shelf). No model is called. A 429 is that round skipped. Off until hq/post_timer.on exists."""
    if not (root / "hq" / "post_timer.on").exists(): return None
    import secrets, uuid
    with urllib.request.urlopen(urllib.request.Request(f"{market}/api/shops", headers={"user-agent": "amazone-hq-town"}), timeout=20) as r: shops = json.load(r)
    me = [s for s in (shops if isinstance(shops, list) else shops.get("shops", [])) if s.get("name") == name]
    if not me: return "not on the shop list"
    # cron fires on the minute and the forum allows a post every 300 s: every third round came a fraction of a second early
    # and got a 429 (07:15). Wait out what is left of the five minutes when it is under a minute.
    try:
        last = max((float(json.loads(l).get("ts") or 0) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-200:] if '"forum_post"' in l), default=0)
        left = last + 303 - time.time()
        if 0 < left < 60: time.sleep(left)
        elif left >= 60: return None                      # too soon after the last post (an extra run of lifeline): the forum would answer 429
    except (OSError, ValueError): pass
    now = time.time()
    nonce = secrets.token_hex(8)
    (root / "hq" / "post_ticket.json").write_text(json.dumps({"nonce": nonce, "ts": int(now)}), encoding="utf-8")
    body = {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": {"messageId": uuid.uuid4().hex, "role": "ROLE_USER",
            "parts": [{"text": f"[본사 재고 글] {nonce}"}], "metadata": {"from": "본사-게시"}}}}
    req = urllib.request.Request(me[0]["url"].rstrip("/") + "/", data=json.dumps(body).encode(), headers={"content-type": "application/json", "A2A-Version": "1.0", "user-agent": "amazone-hq-town"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: out = json.load(r)
        task = out.get("result", {}).get("task") or out.get("result", {})
        said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
    except Exception as e: said = f"{type(e).__name__}: {e}"
    with open(root / "hq" / "post_timer.log", "a", encoding="utf-8") as f: f.write(json.dumps({"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "result": said[:120]}, ensure_ascii=False) + "\n")
    return said


def run(root, market, now=None):
    now = now or time.time()
    out = now_in_town(Path(root), market, now)
    post_stats(Path(root), now, market)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--bell", action="store_true", help="only ring the manager for a shelf post, if one is due")
    a = ap.parse_args()
    ap2 = None
    if a.bell:                                            # the five-minute timer when it is on; else the 15-minute call to the manager
        if (Path(a.dir) / "hq" / "post_timer.on").exists(): print(post_timer(Path(a.dir), a.market, "아마-ZONE", time.time()))
        else: post_bell(Path(a.dir), time.time())
        raise SystemExit(0)
    o = run(a.dir, a.market)
    print(o["at"], o["in_town"], [(f["family"], f["people_now"], f["in_stock_here"], f["our_past_buyers"]) for f in o["families"][:12]])
