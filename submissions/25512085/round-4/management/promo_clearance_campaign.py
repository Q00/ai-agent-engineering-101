"""Time-boxed clearance campaign on the existing promotion/radar handoff."""
from datetime import datetime
import hashlib
import math
import re
import sqlite3
from contextlib import closing

from promo_clearance_handoff import KST, NAMES, atomic, body, confirmed, eligible, load

INTENT = re.compile(r"찾|구하|구해|사고\s*싶|살\s*(?:수|곳)|못\s*(?:샀|사|구)|품절|있(?:나요|을까요|는지)|구합니다")
MISS = re.compile(r"못\s*(?:샀|사|구)|품절")
UNSUPPORTED = re.compile(r"보증|워런티|이상|이하|소비기한|유통기한|유기농|무가당|무지방|초코|딸기|통밀")
ALIAS = re.compile(r"([가-힣]{2,12})(?:-[0-9a-fA-F]{4,12})?")
SETS = {
    "G53c53244": ("두유",), "G665254bc": ("취나물", "나물"), "Gecd01ada": ("취나물", "나물"),
    "G700ccf38": ("요거트", "요구르트"), "G0011e806": ("우유", "락토프리"),
    "G17d416cc": ("우유", "저지방"), "G78043c87": ("단팥빵", "팥빵", "빵"), "Gfd644e44": ("치아바타", "빵"),
}
SPEC = re.compile(r"(?<!\d)\d+(?:[.,]\d+)?\s*(?:ml|밀리리터|kg|g|개입|팩|개)", re.I)
CLOSE = "매장에 오셔서 문의해 주세요."
CONFIG = "clearance-campaign.json"
STATE = "clearance-campaign-state.json"
_window = {}
_posts = {}


def six_hour_posts(recent, now, scan):
    global _posts, _window
    batch, _window = scan(recent, _window, now)
    _posts.update((p["id"], p) for p in batch if type(p.get("id")) is int
                  and type(p.get("ts")) in (int, float) and now - 21600 <= p["ts"] <= now)
    _posts = {pid: p for pid, p in _posts.items() if now - 21600 <= p["ts"] <= now}
    return list(_posts.values())


def slot_at(now):
    cadence = 900 if 6 <= datetime.fromtimestamp(now, KST).hour < 9 else 1800
    key = now - now % cadence
    return key, key + cadence


def config_path(project):
    return project.parent / "client-app" / "workers" / CONFIG


def summary_interval(project, slot, now):
    """Allow one ordinary summary after a confirmed clearance at the shared cooldown."""
    config = config_path(project)
    try:
        cfg, state = load(config), load(config.with_name(STATE))
        if cfg["start"] <= now < cfg["end"] and not state.get("stopped"):
            _, _, root_id, _, _ = last_posts(slot, now)
            if root_id is not None and root_id == state.get("clearance_id"):
                return 360
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        pass
    return 900


def last_posts(slot, now):
    with closing(sqlite3.connect((slot / "attempts.sqlite3").as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        attempted, root_id = db.execute("SELECT attempted,post_id FROM promo_forum WHERE post_id IS NOT NULL "
                                        "ORDER BY attempted DESC LIMIT 1").fetchone() or (0, None)
        latest_root = db.execute("SELECT max(attempted) FROM promo_forum").fetchone()[0] or attempted
        reply_attempt = db.execute("SELECT max(attempted) FROM promo_forum_replies").fetchone()[0] or 0
        replies = db.execute("SELECT thread_id,attempted,post_id FROM promo_forum_replies").fetchall()
    return max(latest_root, reply_attempt), latest_root, root_id, {r[0] for r in replies}, sum(
        r[2] is not None and r[1] > now - 3600 for r in replies)


def make_replies(posts, rows, stock, now, handled):
    result = []
    touched = set(handled) | {p.get("thread") for p in posts if p.get("role") == "shop"
                             and p.get("author") == "온종일마트"}
    for post in sorted(posts, key=lambda x: x["ts"] if type(x.get("ts")) in (int, float) else 0, reverse=True):
        pid, stamp = post.get("id"), post.get("ts")
        match = ALIAS.fullmatch(str(post.get("author", "")))
        if (not match or post.get("role") not in ("buyer", "customer") or post.get("thread") is not None
                or type(pid) is not int or pid <= 0 or pid in touched
                or type(stamp) not in (int, float) or not 0 <= now - stamp <= 21600):
            continue
        message = str(post.get("text", ""))[:1500]
        if UNSUPPORTED.search(message):
            continue
        for clause in re.split(r"(?<!\d)\.|\.(?!\d)|[!?\n;]", message):
            if (not INTENT.search(clause) or re.search(r"팝니다|판매합니다|팔아요", clause)
                    or (not MISS.search(clause) and re.search(r"구매했|샀어요|샀습니다", clause))):
                continue
            for hours, sku, _ in rows:
                if hours <= 1 / 6 or not any(term in clause for term in SETS[sku]):
                    continue
                if (("저지방" in clause and sku != "G17d416cc") or
                        (re.search("락토프리|소화잘", clause) and sku != "G0011e806") or
                        (("치아바타" in clause and sku != "Gfd644e44") or
                         ("팥빵" in clause and sku != "G78043c87"))):
                    continue
                label = NAMES[sku]
                compact = lambda v: re.sub(r"\s+", "", v).lower().replace("밀리리터", "ml")
                label_specs = {compact(v) for v in SPEC.findall(label)} | {
                    v + "개" for v in re.findall(r"×(\d+)", label)
                }
                if any(compact(v) not in label_specs for v in SPEC.findall(clause)):
                    continue
                text = (f"{match[1]}님, 온종일마트에 찾으시던 {label} 마감특가 재고가 있어요"
                        f"(남은 기한 약 {math.ceil(hours)}시간). 매장에 오셔서 "
                        f"‘{label} 결제서 주세요’라고 말씀해 주세요. {CLOSE}")
                if len(text) <= 170:
                    result.append(dict(thread_id=pid, post_ts=stamp, kind="B", sku=sku,
                                       stock_count=stock[sku], text=text))
                    touched.add(pid)
                break
            if pid in touched:
                break
    return result


def tick(project, slot, config_path, posts, stock, now):
    cfg = load(config_path)
    if not cfg["start"] <= now < cfg["end"] or not (slot / "auto-enabled").is_file():
        return None
    catalog = load(project / "app/market-control/shop_catalog.json")
    rows = eligible(cfg["baseline"], cfg["stamp"], catalog, stock, now, max_catalog_age=899)
    last, last_root, root_id, handled, used = last_posts(slot, now)
    replies = make_replies(posts, rows, stock, now, handled)
    state_file = config_path.with_name(STATE)
    state = load(state_file) if state_file.exists() else {}
    # A conflicting or temporarily missing catalog must not terminate the campaign.
    if not rows and all(not stock.get(e["sku"]) or now >= cfg["stamp"] + e["hours"] * 3600
                        for e in cfg["baseline"]):
        state["stopped"] = True
    key, next_slot = slot_at(now)
    previous = state.get("text")
    if previous and state.get("cleared_text") != previous:
        posted = confirmed(slot, previous)
        if posted:
            state.update(clearance_id=posted["id"], cleared_text=previous,
                         first_clearance_id=state.get("first_clearance_id", posted["id"]))
        elif now - state.get("armed_at", now) > 360:
            # A reply may preempt a pending handoff; retry in the same slot if still safe.
            state.update(slot=0, text=None)
    if (not state.get("stopped") and rows and key >= cfg["first_slot"]
            and state.get("slot", 0) < key and now - last >= 310 and now - last_root >= 360):
        # A regular summary must be confirmed in between clearance posts.
        if not state.get("clearance_id") or state["clearance_id"] != root_id:
            arm = slot / "approved.json"
            ready = not arm.exists()
            if not ready:
                old = load(arm)
                ready = now - old["approved_at"] > 360 or confirmed(slot, old["text"]) is not None
            safe = [row for row in rows if row[0] > 0.1]
            if ready and safe:
                from promo_gap import can_handoff
                text = body(safe, now, True)
                if not (slot / "replies-paused").exists() and can_handoff(slot, now, text):
                    atomic(arm, {"text": text, "approved_at": now, "sha256": hashlib.sha256(text.encode()).hexdigest()})
                    state.update(slot=key, text=text, armed_at=now)
    queued = replies[:max(0, 6-used)]
    seen = dict(state.get("reply_candidates", []))
    for item in queued:
        seen.setdefault(str(item["thread_id"]), now)
    seen = {key: val for key, val in seen.items() if now - val <= 21600}
    diag = dict(state, updated_at=now, candidates=len(replies), queued=len(queued),
                next_slot=None if state.get("stopped") or next_slot >= cfg["end"] else next_slot,
                reply_candidates=list(seen.items()))
    atomic(state_file, diag)
    return queued


def handoff(project, slot, posts, stock, ordinary, now, scan):
    config = config_path(project)
    if not config.is_file():
        return ordinary
    try:
        cfg = load(config)
        if not cfg["start"] <= now < cfg["end"]:
            return ordinary
        replies = tick(project, slot, config, six_hour_posts(posts, now, scan), stock, now)
    except (OSError, ValueError, TypeError, KeyError, StopIteration, sqlite3.Error) as exc:
        print("[clearance] deferred", type(exc).__name__, flush=True)
        return ordinary
    if replies is None:
        return ordinary
    cleared = {p["thread_id"] for p in replies}
    return (replies + [r for r in ordinary if r["thread_id"] not in cleared])[:6]
