"""The mini app's chart cards' data (12/02, owner: "a deck of chart cards"; written by app_gen3.py into app/viz.json).

One key per card, so a card reads only its own key (app/cards.js). Every block carries "n" (how many rows it stands on)
so a card can say "아직 N건" instead of drawing an empty chart. Sources are read-only and public or the shop's own logs:
  flow     logs/talk.jsonl (who asked, the answer, the kit's "checkout" field) + the market ledger (order, settle)
           + the public forum (GET /api/forum?role=buyer, kept in <state>/app-forum.jsonl; no token)
  hours    logs/talk.jsonl + this shop's settles in the ledger, per KST day and hour
  wallet   logs/wallet.jsonl (shop wallet) + .kit/rank.jsonl
  replies  logs/talk.jsonl (the last visits' messages and replies, who answered) + the ledger (what followed)   12/11
  missed   the ledger's settles at other shops after a visit to us, by item, and whether we held it then        12/11
Nothing here is guessed: a step that is read from words (a reply's text, a forum post) says so with "by": "words".
Buyer names never leave this file; only counts and shop names (public) are written.
"""
import json
import re
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

SEOUL = timezone(timedelta(hours=9))
TRACK_S = 3600          # without an order row: a visit is followed this long after its last message
GAP_S = 900             # without an order row: messages further apart than this are separate visits
FORUM_EVERY = 120

# the same word rules as kit/metrics.py (C3), so the app and the metrics agree on "sent a checkout"
SENT_WORDS = re.compile(r"결제서를 (?:함께 |바로 |지금 )?(?:보냅니다|보내요|보내드려요|보내드립니다|드립니다|첨부했습니다)|"
                        r"서명된 결제서(?:입니다|를 보냅니다)|서명 결제서를 보냅니다|결제서 ID는 co-")
PAUSE_WORDS = re.compile(r"결제서 (?:발급|발행)(?:을|은)? ?(?:잠시 |일시 |점검을 위해 )?(?:중지|멈)")
NONE_WORDS = re.compile(r"재고가 없|재고에 없|없습니다|없어요|품절|찾지 못")
ASK_WORDS = re.compile(r"SKU|상품명을 알려|원하시는|어떤 상품|알려주세요")
POST_TAGS = [("가격", re.compile(r"가격|싸|비싸|저렴|크레딧|할인|값")),
             ("등급·신선", re.compile(r"등급|신선|상태|품질")),
             ("기한", re.compile(r"기한|유통|남은 시간|소비기")),
             ("재고", re.compile(r"재고|품절|없어서|없더"))]
GRADE_RANK = {"A": 3, "B": 2, "C": 1}


def kst(ts):
    return datetime.fromtimestamp(ts, SEOUL)


# ---------- forum (public, accumulated because the API returns only the latest 100) ----------
_forum = {"at": 0}


def forum_posts(state, market, now):
    path = state / "app-forum.jsonl"
    if now - _forum["at"] >= FORUM_EVERY:
        _forum["at"] = now
        seen = set()
        if path.exists():
            for line in open(path, encoding="utf-8"):
                try:
                    seen.add(json.loads(line)["id"])
                except (ValueError, KeyError):
                    pass
        try:
            with urllib.request.urlopen(market + "/api/forum?role=buyer", timeout=8) as r:
                page = json.load(r)
            new = [{k: p.get(k) for k in ("id", "ts", "author", "text")} for p in page
                   if isinstance(p, dict) and p.get("role") == "buyer" and p.get("id") not in seen]
            if new:
                with open(path, "a", encoding="utf-8") as f:
                    for p in sorted(new, key=lambda p: p["id"]):
                        f.write(json.dumps(p, ensure_ascii=False) + "\n")
        except Exception:                               # the market is away: the cache stays as it is
            pass
    out = []
    if path.exists():
        for line in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def post_tags(text):
    return [k for k, rx in POST_TAGS if rx.search(text or "")] or ["그 밖의 말"]


# ---------- flow ----------
def _our_live_skus(rows, keys):
    """sku -> list of (from_ts, to_ts, grade_rank) for each unit this shop held; from the ledger only."""
    held = {}
    for r in rows:
        d, k = r.get("data") or {}, r.get("kind")
        if k == "supply" and d.get("shop") in keys:
            for u in d.get("units") or []:
                uid = u["unit"] if isinstance(u, dict) else u
                held[uid] = [d.get("sku"), r["ts"], None]
        elif k == "settle" and d.get("unit") in held:
            held[d["unit"]][2] = r["ts"]
        elif k == "expire" and d.get("shop") in keys:
            for u in d.get("units") or []:
                if u in held:
                    held[u][2] = r["ts"]
    out = defaultdict(list)
    for sku, a, b in held.values():
        out[sku].append((a, b or 9e12))
    return out


def _visits(talk, orders):
    """Group talk rows into visits: one buyer's one order (the order row that was open at the message)."""
    by_buyer = defaultdict(list)
    for o in orders:
        by_buyer[o["buyer"]].append(o)
    visits, open_ = [], {}
    for t in sorted(talk, key=lambda t: t["ts"]):
        who = t.get("from") or "?"
        order = next((o for o in by_buyer.get(who, []) if o["ts"] - 60 <= t["ts"] <= o["expires"] + 60), None)
        key = (who, order["order"]) if order else None
        v = open_.get(who)
        same = v and ((key and v["key"] == key) or (not key and not v["key"] and t["ts"] - v["last"] <= GAP_S))
        if not same:
            v = {"who": who, "key": key, "order": order, "first": t["ts"], "last": t["ts"], "rows": []}
            visits.append(v)
            open_[who] = v
        v["last"] = t["ts"]
        v["rows"].append(t)
    return visits


def _answer(rows):
    """What the shop gave: a checkout (exact from the kit's field in gen 3, else the reply's words), or why not."""
    exact = [r for r in rows if isinstance(r.get("checkout"), bool)]
    if any(r.get("checkout") for r in exact):
        return "결제서 보냄", "kit"
    replies = " ".join(str(r.get("reply") or "") for r in rows)
    if not exact and SENT_WORDS.search(replies):
        return "결제서 보냄", "words"
    by = "words"
    if PAUSE_WORDS.search(replies):
        return "못 보냄 · 발급 멈춤", by
    if NONE_WORDS.search(replies):
        return "못 보냄 · 품목 없음", by
    if ASK_WORDS.search(replies):
        return "못 보냄 · 되물음", by
    return "못 보냄 · 안내만", by


def flow_block(talk, rows, keys, names, posts, since, until, now, at=None):
    """The visits that started in [since, until), their outcome as of `at` (default now)."""
    at = at or now
    orders = [{"order": (r.get("data") or {}).get("order"), "buyer": (r.get("data") or {}).get("buyer"), "ts": r["ts"],
               "expires": (r.get("data") or {}).get("expires") or r["ts"] + 600}
              for r in rows if r.get("kind") == "order" and since - 7200 <= r["ts"] < until]
    settles = defaultdict(list)
    for r in rows:
        if r.get("kind") == "settle" and since <= r["ts"] < until + TRACK_S and r["ts"] <= at:
            settles[(r.get("data") or {}).get("buyer")].append(r)
    shop_of = {}
    for r in rows:
        d = r.get("data") or {}
        if r.get("kind") == "join" and d.get("url") and d.get("name"):
            shop_of[d["url"]] = d["name"]
    live = _our_live_skus(rows, keys)
    talk = [t for t in talk if since <= t["ts"] < until and t["ts"] <= at]
    paths, pend = Counter(), 0
    words_steps = Counter()
    shop_posts = defaultdict(Counter)
    visits = _visits(talk, orders)
    for v in visits:
        a, a_by = _answer(v["rows"])
        if a_by == "words":
            words_steps["answer"] += 1
        o = v["order"]
        if o:
            hit = [s for s in settles.get(v["who"], []) if (s.get("data") or {}).get("order") == o["order"]]
            end = o["expires"] + 60
        else:
            hit = [s for s in settles.get(v["who"], []) if v["first"] <= s["ts"] <= v["last"] + TRACK_S]
            end = v["last"] + TRACK_S
        c = d_ = None
        if hit:
            s = hit[0]
            sd = s.get("data") or {}
            if sd.get("shop") in keys:
                b = "우리 가게에서 삼"
            else:
                b = "다른 가게에서 삼"
                shop = shop_of.get(sd.get("shop"), "목록에 없는 가게")
                d_ = shop
                spans = live.get(sd.get("sku"), [])
                ours = [x for x in spans if x[0] <= v["first"] <= x[1]]
                if not ours:
                    c = "우리 선반에 없던 품목"
                elif a == "결제서 보냄":
                    c = "우리 선반에도 있던 품목"
                else:
                    c = "우리 선반에도 있던 품목"
                for p in posts:
                    if p.get("author") == v["who"] and s["ts"] <= (p.get("ts") or 0) <= s["ts"] + 3 * 3600 \
                            and shop.split("(")[0].strip() and shop.split("(")[0].strip() in (p.get("text") or ""):
                        for tag in post_tags(p.get("text")):
                            shop_posts[shop][tag] += 1
        elif at < end:
            b = "결과 기다림"
            pend += 1
        else:
            b = "안 삼"
        paths[(a, b, c, d_)] += 1
    n = sum(paths.values())
    kpi = Counter()
    for (a, b, c, d_), k in paths.items():
        kpi[b] += k
        if a == "결제서 보냄":
            kpi["결제서 보냄"] += k
    # 12/03 audit: n counts visits (one buyer's one order), not people; "people" is the distinct buyers among them
    return {"n": n, "people": len({v["who"] for v in visits}), "since": int(since), "until": int(min(until, at)),
            "paths": [{"a": a, "b": b, "c": c, "d": d_, "n": k} for (a, b, c, d_), k in paths.most_common()],
            "kpi": {"visits": n, "checkout": kpi["결제서 보냄"], "ours": kpi["우리 가게에서 삼"],
                    "other": kpi["다른 가게에서 삼"], "none": kpi["안 삼"], "pending": kpi["결과 기다림"]},
            "words": dict(words_steps),
            "shop_posts": {s: dict(c) for s, c in shop_posts.items()}}


# 12/03 (owner): gen 1 ended at 11/28 21:14:18 KST (r4-rebuild failure-lab/gen1-final/FROZEN.md). The old "gen2" window
# ran from the first talk row (11/26 19:42, when talk.jsonl began) to gen 3 and so held gen 1's visits too.
GEN1_END = 1795868058


def flow_data(talk, rows, keys, names, posts, start, now):
    gen3 = flow_block(talk, rows, keys, names, posts, start, now + 1, now)
    hour_ago = flow_block(talk, rows, keys, names, posts, start, now - 3600, now, at=now - 3600)
    first = min((t["ts"] for t in talk), default=start)
    gen1 = flow_block(talk, rows, keys, names, posts, first, min(GEN1_END, start), now)
    gen2 = flow_block(talk, rows, keys, names, posts, max(first, GEN1_END), start, now)
    forum_since = min((p.get("ts") or now for p in posts), default=None)
    return {"at": int(now), "gen3": gen3, "hour_ago": hour_ago["kpi"] if hour_ago["n"] else None, "gen2": gen2, "gen1": gen1,
            "forum_since": int(forum_since) if forum_since else None,
            "rules": {"visit": "한 손님의 주문 하나(원장 order)에 보낸 메시지들. order가 없으면 15분 안의 메시지",
                      "outcome": "같은 주문의 settle(원장). order가 없으면 마지막 메시지 뒤 1시간 안의 settle",
                      "answer": "3세대는 키트의 checkout 칸, 1·2세대는 답 글자(metrics.py와 같은 규칙)",
                      "why": "다른 가게의 그 품목이 그때 우리 선반에 있었나(원장)와 우리가 결제서를 보냈나",
                      "posts": "산 뒤 3시간 안에 그 손님이 그 가게 이름을 넣어 쓴 글의 낱말(가격·등급·기한·재고)"}}


# ---------- hours ----------
# ---------- 12/11 (owner, r4-app-react compare/IDEAS.md 1 and 2): 손님 › 최근 응대, 다른 가게에서 산 품목 ----------
# Two more cards' data from the same sources and the same visit and outcome rules as flow_block; nothing is guessed.
# Buyer names stay out: a turn's text has the buyer's handle and name replaced by "손님" (the texts themselves are
# logs/talk.jsonl, which is part of the submission).
REPLY_KEEP, REPLY_HOURS, TURN_KEEP = 8, 48, 3
TEXT_CUT, REPLY_CUT = 240, 360


def _mask(text, who):
    s, who = str(text or ""), str(who or "")
    name = who.split("-")[0]
    if who:
        s = s.replace(who, "손님")
    if len(name) >= 2:
        s = s.replace(name + "님", "손님").replace(name, "손님")
    if len(name) >= 3:
        s = s.replace(name[1:] + "님", "손님")
    return s


def _cut(s, n):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _since_visits(talk, rows, since, now):
    """Visits that started in [since, now] and each buyer's settles after `since` (the inputs flow_block builds)."""
    orders = [{"order": (r.get("data") or {}).get("order"), "buyer": (r.get("data") or {}).get("buyer"), "ts": r["ts"],
               "expires": (r.get("data") or {}).get("expires") or r["ts"] + 600}
              for r in rows if r.get("kind") == "order" and since - 7200 <= r["ts"] <= now]
    settles = defaultdict(list)
    for r in rows:
        if r.get("kind") == "settle" and since <= r["ts"] <= now:
            settles[(r.get("data") or {}).get("buyer")].append(r)
    return _visits([t for t in talk if since <= t["ts"] <= now], orders), settles


def _outcome(v, settles, keys, now):
    """What followed a visit, by flow_block's rule: (label, the settle row or None)."""
    o = v["order"]
    if o:
        hit = [s for s in settles.get(v["who"], []) if (s.get("data") or {}).get("order") == o["order"]]
        end = o["expires"] + 60
    else:
        hit = [s for s in settles.get(v["who"], []) if v["first"] <= s["ts"] <= v["last"] + TRACK_S]
        end = v["last"] + TRACK_S
    if hit:
        return ("우리 가게에서 삼" if (hit[0].get("data") or {}).get("shop") in keys else "다른 가게에서 삼"), hit[0]
    return ("결과 기다림" if now < end else "안 삼"), None


def replies_data(talk, rows, keys, start, now):
    """The last visits as they were said: the buyer's message, the shop's reply, who answered (talk "by": mind = the
    agent's model run, tool = one of its forged tools answered directly) and what the ledger shows afterwards."""
    since = max(start, now - REPLY_HOURS * 3600)
    visits, settles = _since_visits(talk, rows, since, now)
    shop_of = {}
    for r in rows:
        d = r.get("data") or {}
        if r.get("kind") == "join" and d.get("url") and d.get("name"):
            shop_of[d["url"]] = d["name"]
    by = Counter(str(t.get("by") or "?") for v in visits for t in v["rows"])
    out = []
    for v in sorted(visits, key=lambda v: v["last"], reverse=True)[:REPLY_KEEP]:
        a, a_by = _answer(v["rows"])
        b, hit = _outcome(v, settles, keys, now)
        sd = (hit or {}).get("data") or {}
        out.append({"at": int(v["first"]), "last": int(v["last"]), "turns_n": len(v["rows"]), "answer": a, "answer_by": a_by,
                    "outcome": b, "shop": shop_of.get(sd.get("shop"), "목록에 없는 가게") if b == "다른 가게에서 삼" else None,
                    "item": sd.get("name") or sd.get("sku") if hit else None,
                    "turns": [{"ts": int(t["ts"]), "text": _cut(_mask(t.get("text"), v["who"]), TEXT_CUT),
                               "reply": _cut(_mask(t.get("reply"), v["who"]), REPLY_CUT), "by": t.get("by"),
                               "checkout": t.get("checkout") if isinstance(t.get("checkout"), bool) else None,
                               "wait": t.get("wait_secs")} for t in v["rows"][-TURN_KEEP:]]})
    return {"n": len(visits), "since": int(since), "hours": REPLY_HOURS, "by": dict(by), "visits": out}


def missed_data(talk, rows, keys, start, now, top=8):
    """What buyers bought at another shop after asking us (the ledger's settle), split by whether this shop held that
    item when they asked. Counts per item; the item name is the ledger's."""
    visits, settles = _since_visits(talk, rows, start, now)
    live = _our_live_skus(rows, keys)
    not_held, held, names = Counter(), Counter(), {}
    for v in visits:
        b, hit = _outcome(v, settles, keys, now)
        if b != "다른 가게에서 삼":
            continue
        sd = hit.get("data") or {}
        sku = sd.get("sku") or sd.get("item") or "?"
        names[sku] = sd.get("name") or names.get(sku) or sku
        ours = any(x[0] <= v["first"] <= x[1] for x in live.get(sku, []))
        (held if ours else not_held)[sku] += 1
    rows_of = lambda c: [{"sku": k, "name": names[k], "n": n} for k, n in c.most_common(top)]
    return {"n": sum(not_held.values()) + sum(held.values()), "since": int(start),
            "not_held_n": sum(not_held.values()), "not_held_kinds": len(not_held), "not_held": rows_of(not_held),
            "held_n": sum(held.values()), "held_kinds": len(held), "held": rows_of(held)}


def hours_data(talk, rows, keys, start, now, days=7):
    today = kst(now).date()
    first = today - timedelta(days=days - 1)
    grid = {}
    for i in range(days):
        grid[(first + timedelta(days=i)).isoformat()] = [[0, 0] for _ in range(24)]
    for t in talk:
        d = kst(t["ts"])
        if d.date().isoformat() in grid:
            grid[d.date().isoformat()][d.hour][0] += 1
    for r in rows:
        if r.get("kind") == "settle" and (r.get("data") or {}).get("shop") in keys:
            d = kst(r["ts"])
            if d.date().isoformat() in grid:
                grid[d.date().isoformat()][d.hour][1] += 1
    s = kst(start)
    return {"at": int(now), "days": [{"date": k, "h": v} for k, v in grid.items()],
            "start": {"date": s.date().isoformat(), "hour": s.hour}, "now_hour": kst(now).hour,
            "n": sum(c[0] for v in grid.values() for c in v),
            "n3": sum(1 for t in talk if t["ts"] >= start),
            "settles": sum(c[1] for v in grid.values() for c in v)}


# ---------- wallet ----------
def wallet_data(wallet_rows, rank_rows, start, now, hours=96):
    since = now - hours * 3600
    pts, last_h = [], None
    for e in wallet_rows:
        if e.get("wallet") != "shop" or e.get("ts", 0) < since:
            continue
        h = int(e["ts"] // 1800)                       # one point per half hour
        if h != last_h:
            pts.append([int(e["ts"]), round(e["tokrw"], 1)])
            last_h = h
        else:
            pts[-1] = [int(e["ts"]), round(e["tokrw"], 1)]
    rk, last_h = [], None
    for e in rank_rows:
        if e.get("ts", 0) < since or not e.get("rank"):
            continue
        h = int(e["ts"] // 3600)
        if h != last_h:
            rk.append([int(e["ts"]), e["rank"]])
            last_h = h
    at_start = next((p[1] for p in pts if p[0] >= start), None)
    return {"at": int(now), "start": int(start), "capital": 5000.0, "pts": pts, "rank": rk,
            "at_gen3_start": at_start, "n": len(pts), "n3": sum(1 for p in pts if p[0] >= start)}
