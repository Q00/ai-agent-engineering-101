#!/usr/bin/env python3
"""온종일마트 홍보 초안 생성기: 실제 재고와 등급만 안내."""
import json
import hashlib
from contextlib import closing
from collections import Counter
import os
import re
import sqlite3
import sys
import tempfile
import time
import unicodedata
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from promo_copy_rules import BUYER, HEADER, NOTIFY, choose_sku, item_label, safe_copy
from promo_gap import GAP, can_handoff, state as forum_state
from promo_catalog import drafts as catalog_drafts
from card_format import build as build_card, write_card

FORMAT = 'village-forum-v6-category-summary'
CLOSING = '매장에 오셔서 품목명이나 SKU로 문의해 주세요. 확인 후 바로 서명 결제서를 보내드립니다.'
POST_LIMIT = 900

BASE = "https://market.ourolabs.ai"
PROJ = Path(r"C:\ProgramData\AquariumMarketApproval\project")
PROMO_DIR = PROJ / "app" / "promo"
LATEST_PATH = PROMO_DIR / "latest.json"
LIVE_INV_PATH = PROJ / "app" / "market-control" / "live_inventory.json"
OPP_PATH = PROJ / "app" / "market-control" / "opportunities.json"
POLICY_PATH = PROJ / "policy.json"

SHORT_LABELS = {
    "Gab7c8b3d": "난각1번 계란 20구",
    "G02f9f99c": "한상궁 총각김치 2kg",
    "G159be1f8": "반찬천국 취나물",
    "Gd0204ca5": "국산콩 연두부 5팩",
    "G53c53244": "두유 GT 24팩",
    "G0033fd0a": "뼈없는 갈비탕 10봉",
    "G0102056d": "김수미 총각김치 2kg",
    "Gee21123c": "호랑이 포기김치 2kg",
    "G5e1cf31d": "무가당 그릭요거트 2개",
    "G3c4127d8": "햅쌀 백미 2kg",
    "G0467ce40": "씻어나온쌀 5kg",
    "G08f8a849": "새청무 햅쌀 5kg",
    "G0746760c": "동서 둥굴레차 50T",
    "G006670f7": "국산 귀리 2kg",
    "G2b27288a": "국산 현미 2kg",
    "G00b8acf0": "몽베스트 생수 2L×6",
    "G00a44d3b": "크라운 땅콩카라멜",
    "G00c60e91": "UCC 코나 커피 12입",
    "G180066f2": "군산 엄마손 칼국수",
    "G35745411": "국내산 시금치 1kg",
    "Ge7c7a1f6": "크리넥스 3겹 24롤",
    "G831b99a0": "갤럭시 버즈4 프로",
    "Gee8c9d75": "에어팟 프로 3세대",
    "G4e4eabdb": "삼성 냉장고 298L",
    "G0667d440": "지누스 매트리스 Q",
    "G9c9f8f94": "삼성 50인치 4K TV",
}

_CAT_CACHE = {"ts": 0, "map": {}}

def get_json(path: str):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "onjongil-promo/4"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.loads(r.read().decode("utf-8"))


def get_catalog_map() -> dict:
    now = time.time()
    if _CAT_CACHE["map"] and now - _CAT_CACHE["ts"] < 1800:
        return _CAT_CACHE["map"]
    try:
        raw = get_json("/api/catalog")
        items = raw if isinstance(raw, list) else (raw.get("items") or raw.get("catalog") or [])
        cmap = {x.get("sku"): x for x in items if isinstance(x, dict) and x.get("sku")}
        if cmap:
            _CAT_CACHE["ts"] = now
            _CAT_CACHE["map"] = cmap
    except Exception:
        pass
    return _CAT_CACHE["map"]


def _read_dict(path):
    try:
        with path.open("rb") as f:
            b = f.read(2_000_001)
        data = json.loads(b) if len(b) <= 2_000_000 else {}
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


_FOCUS = (
    r"연어|멸치|생선|해산물", r"반찬|김치|자반|볶음", r"계란|달걀", r"연두부|두부",
    r"사과|과일", r"햇반|즉석밥", r"채소|나물|취나물|부추|시금치",
)


def _demand_scores(items, radar):
    scores = {}
    for row in (radar.get("town_thinking") or {}).get("top_items", [])[:15]:
        if isinstance(row, dict):
            n = row.get("residents_count")
            if type(n) is not int or not 0 < n <= 200:
                continue
            matched_focus = [i for i, rx in enumerate(_FOCUS) if re.search(rx, str(row.get("item") or ""))]
            for x in items:
                if x["sku"] == row.get("sku") or any(re.search(_FOCUS[i], x["name"] + x["category"]) for i in matched_focus):
                    scores[x["sku"]] = max(n, scores.get(x["sku"], 0))
    for row in radar.get("tracked_buyers") or []:
        if isinstance(row, dict) and row.get("sku") and type(row.get("mentions")) is int:
            sku = row["sku"]
            scores[sku] = scores.get(sku, 0) + min(4, max(0, row["mentions"]))
    return scores


_CATEGORY_ORDER = (
    ("fruit", "🍎 과일"), ("vegetable", "🥬 야채"), ("side", "🍱 소포장 반찬"),
    ("quick", "🍚 간편식"), ("fish", "🐟 생선"), ("meat", "🥩 삼겹살·고기"),
    ("egg", "🥚 계란·두부"), ("tea", "☕ 차·커피"),
)
_SHORT_PROMO_NAMES = {
    "G36ca7485": "가정용 사과", "G42d033fd": "국내산 부추", "G35745411": "국내산 시금치",
    "G1f5bc355": "쌈채소 모듬", "Ga90c3b80": "돌김자반볶음", "Gca37a3a4": "햇반 찰기가득",
    "G31c40343": "볶음용 지리멸치", "G096c38d0": "순살 연어구이", "G6e208aec": "도드람 삼겹살",
    "G180066f2": "엄마손 칼국수", "Gf0b74b2f": "미역줄기볶음",
}
_PACK_BULK = re.compile(r"(?:[1-9]\d{1,3})\s*(?:개입|개|팩|봉|입|롤|포|구)(?![a-z])|"
                        r"(?:[×*]|\bx)\s*(?:[1-9]\d{1,3})(?!\d)|대용량|벌크|업소용", re.I)
_PACK_MASS = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g|ml|l)(?![a-z])", re.I)


def _catalog_rows(path):
    try:
        with path.open("rb") as f:
            b = f.read(16 * 1024 * 1024 + 1)
        return json.loads(b) if len(b) <= 16 * 1024 * 1024 else None
    except (OSError, ValueError, RecursionError):
        return None


def _classification_data(skus):
    root = PROJ / "data" / "catalog-map"
    pointer = _read_dict(root / "latest.json").get("run")
    if not isinstance(pointer, str) or not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z", pointer):
        return {}, {}, {}
    folder = root / pointer
    rows = _catalog_rows(folder / "catalog_map.json")
    leaves = _catalog_rows(folder / "leaf_index.json")
    terms = _catalog_rows(folder / "customer_terms.json")
    product = {r["sku"]: r for r in rows or [] if isinstance(r, dict) and r.get("sku") in skus}
    taxonomy = {r["category"]: r for r in leaves or [] if isinstance(r, dict) and isinstance(r.get("category"), str)}
    labels = {}
    for row in (terms or {}).get("terms", []) if isinstance(terms, dict) else []:
        if not isinstance(row, dict):
            continue
        key = row.get("term")
        if not isinstance(key, str) or not re.fullmatch(r"[\w ·/()-]{2,28}", key) or not safe_copy(key):
            continue
        targets = {r.get("category") for r in row.get("targets", []) if isinstance(r, dict)}
        if len(targets) == 1:
            labels.setdefault(next(iter(targets)), []).append(key)
    return product, taxonomy, labels


def _small_pack(name, tags, packs, item, group):
    tags = [x for x in tags if isinstance(x, str)] if isinstance(tags, list) else []
    packs = [x for x in packs if isinstance(x, str)] if isinstance(packs, list) else []
    # Catalog tags identify explicit/derived small packs. Names backstop multiplier
    # counts missing from package_mentions (e.g. "210g x 12").
    if _PACK_BULK.search(" ".join([name, *tags, *packs])):
        # The catalog's documented egg-size rule admits exactly 10 eggs.
        if not (item == "계란" and re.search(r"(?<!\d)10\s*구", name)
                and not _PACK_BULK.search(re.sub(r"(?<!\d)10\s*구", "", " ".join([name, *tags, *packs])))):
            return False
    if re.search(r"소\s*포장|낱개|개별\s*포장|소용량|미니팩", " ".join([name, *tags])):
        return True
    if item in ("쌀", "현미", "잡곡"):
        return len(packs) == 1 and bool(re.fullmatch(r"[12](?:\.0)?kg", packs[0], re.I))
    if group not in ("side", "fish", "meat", "quick", "egg"):
        return False
    values = set()
    for m in _PACK_MASS.finditer(" ".join(packs) or name):
        values.add((float(m[1]) * (1000 if m[2].lower() in ("kg", "l") else 1),
                    m[2].lower() in ("ml", "l")))
    return len(values) == 1 and 0 < next(iter(values))[0] <= 500


def _kind_group(row, leaf, term_aliases, name):
    path = str(row.get("suggested_leaf") or row.get("market_category") or "")
    item = str(row.get("standard_item") or "")
    lname = str(leaf.get("leaf") or path.split(">")[-1])
    semantic = " ".join([lname, item, *term_aliases[:24]])
    if re.search(r"햇반|즉석\s*밥|즉석\s*국|갈비탕|칼국수|파스타", name):
        return "quick"
    if re.search(r"연두부|두부|계란", item + name) and "두유" not in item + name:
        return "egg"
    for group, pattern in (
        ("fruit", r"신선과일|제철과일|^과일(?:$| )"),
        ("vegetable", r"신선야채|신선채소|^채소(?:$| )|^나물(?:$| )"),
        ("quick", r"즉석|찌개/탕류|국수/파스타/누들"),
        ("fish", r"가공/조리 생선|생선/해산물|신선생선|^생선(?:$| )"),
        ("meat", r"기타 육류|돼지고기|소고기|육류|삼겹살"),
        ("side", r"반찬/젓갈|김치|가공/조리 해조류|반찬"),
        ("egg", r"계란|두부"), ("tea", r"커피/차|^커피(?:$| )|둥굴레차"),
    ):
        if re.search(pattern, lname + " " + item):
            return group
    for group, pattern in (
        ("fruit",r"사과|배\s*과일|포도|감귤|바나나"),("vegetable",r"시금치|쌈채소|부추|콩나물"),
        ("fish",r"연어|지리멸치|고등어|가자미"),("meat",r"삼겹살|돼지고기|소고기"),
        ("side",r"김자반|깻잎무침|미역줄기볶음|취나물|김치"),("tea",r"커피|둥굴레차|허브차"),
    ):
        if re.search(pattern,name) or (not lname and re.search(pattern, semantic)):
            return group
    return ""


def _display_name(sku, name):
    return _SHORT_PROMO_NAMES.get(sku) or SHORT_LABELS.get(sku) or item_label(name, sku)[:18].rstrip()


_GOODS_ORDER = (
    ("appliance", "🔌 가전"), ("furniture", "🛏️ 가구"), ("bedding", "🛌 침구"),
    ("kitchen", "🍳 주방용품"), ("household", "🧺 생활용품"), ("other", "📦 기타 비식품"),
)


def _goods_group(major, leaf):
    # Leaf-specific categories win when broad labels combine furniture and bedding.
    if re.search(r"침구|이불|베개|매트리스\s*커버|담요|침대\s*패드", leaf):
        return "bedding"
    if re.search(r"가전|실내공기|디지털|음향|영상|카메라|컴퓨터|휴대폰|태블릿", major + " " + leaf):
        return "appliance"
    if re.search(r"주방|조리용품|식기|냄비", major + " " + leaf):
        return "kitchen"
    if re.search(r"가구|홈데코|매트리스|침대|커튼|의자|책상|수납장", major + " " + leaf):
        return "furniture"
    if re.search(r"세탁|청소|위생|생활|욕실|수납|문구", major + " " + leaf):
        return "household"
    return "other"


def _goods_lines(goods):
    out = []
    for key, label in _GOODS_ORDER:
        products = [x for x in goods if x.get("goods_group", "other") == key]
        if not products:
            continue
        names = []
        for x in products:
            grades = [(g, qty) for g,qty in zip("ABC", x["grade"]) if qty]
            mark = "·".join(f"{g}등급" + (f"×{qty}" if qty > 1 or len(grades) > 1 else "") for g,qty in grades)
            names.append(f"{x['short']} {mark}".rstrip())
        out.append(f"{label}: " + ", ".join(names))
    return out


def _recent_goods_a(proj, now, missing):
    """Do not infer a grade from count alone: require a matching A snapshot and lot ages below 48h."""
    if not missing:
        return set()
    snap = _read_dict(proj / "app/market-control/shop_inventory_snapshot.json")
    stamp = snap.get("observed_at")
    if type(stamp) is not int or not 0 <= now-stamp <= 1800:
        return set()
    eligible = {r["sku"] for r in snap.get("items", []) if isinstance(r, dict) and r.get("sku") in missing
                and r.get("count") == missing[r["sku"]] and r.get("ABC") == f"{missing[r['sku']]}/0/0"}
    if not eligible:
        return set()
    try:
        with (proj / "logs/react.jsonl").open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 3 * 1024 * 1024))
            rows = f.read(3 * 1024 * 1024).splitlines()
    except OSError:
        return set()
    recent = {}
    for row in reversed(rows):
        if b'"supply_stock"' not in row:
            continue
        try:
            q = json.loads(row)
            stamp = q.get("ts")
            if q.get("action") != "supply_stock" or type(stamp) not in (int,float) or not 0 <= now-stamp < 48*3600:
                continue
            o = q.get("observation")
            ob = json.loads(o) if isinstance(o,str) else o
            result = ob.get("result") or ob
            if not result.get("ok"):
                continue
            for u in (result.get("confirm") or {}).get("units", []):
                sku, uid, entered = u.get("sku"),u.get("unit"),u.get("supplied_at")
                if (sku in eligible and isinstance(uid,str) and u.get("grade")=="A"
                        and type(entered) in (int,float) and 0 <= now-entered < 48*3600):
                    recent.setdefault(sku,set()).add(uid)
        except (ValueError, TypeError, AttributeError, RecursionError):
            continue
    return {s for s in eligible if len(recent.get(s,set()))==missing[s]}


def collect_context(catalog=None, radar=None, inv=None, policy=None):
    cmap = get_catalog_map() if catalog is None else catalog
    radar = _read_dict(OPP_PATH) if radar is None else radar
    inv = _read_dict(LIVE_INV_PATH) if inv is None else inv
    policy = _read_dict(POLICY_PATH) if policy is None else policy
    now = int(time.time())
    age = inv.get("updated_at")
    if (type(age) not in (int, float) or not 0 <= now - age <= 180 or not cmap
            or inv.get("stock_source") != "market_shops"):
        return [], radar, 0
    rows = inv.get("items") or []
    products, leaves, terms = _classification_data({r["sku"] for r in rows if isinstance(r, dict) and isinstance(r.get("sku"),str)})
    featured = []
    missing_goods = {
        r["sku"]: r["count"] for r in rows if isinstance(r,dict) and type(r.get("count")) is int and r["count"]>0
        and str((cmap.get(r.get("sku")) or {}).get("kind") or "").lower()=="goods"
        and any(type(r.get(f"grade_{g}")) is not int for g in "abc")
    }
    recent_a = _recent_goods_a(PROJ, now, missing_goods)
    for row in rows:
        if not isinstance(row, dict):
            continue
        sku, qty = row.get("sku"), row.get("count")
        ci = cmap.get(sku) or {}
        kind = str(ci.get("kind") or "").lower()
        if kind not in ("goods", "food") or type(qty) is not int or qty <= 0:
            continue
        name = str(ci.get("name") or row.get("name") or sku)
        grade = tuple(row.get(f"grade_{g}") for g in "abc")
        if any(type(n) is not int or n < 0 for n in grade) or sum(grade) != qty or row.get("grade_count_matches") is not True:
            if kind == "goods" and sku in recent_a:
                grade = (qty, 0, 0)
            else:
                # Current public counts remain usable. Never infer grade or a
                # deadline from them, or let missing grades hide other stock.
                grade = (0, 0, 0)
        h = row.get("min_h")
        h = int(h) if type(h) in (int, float) and 0 <= h < 100000 else None
        if not any(grade):
            h = None
        is_urgent = kind == "food" and grade[2] > 0 and h is not None and h <= float(policy.get("urgent_hours", 18))
        catalog_row = products.get(sku) or {"market_category": ci.get("category")}
        leaf = catalog_row.get("suggested_leaf") or catalog_row.get("market_category") or ""
        group = _kind_group(catalog_row, leaves.get(leaf, {}), terms.get(leaf, []), name) if kind=="food" else ""
        short = _display_name(sku, name)
        small = kind=="food" and _small_pack(name, catalog_row.get("attribute_tags"), catalog_row.get("package_mentions"),
                                            catalog_row.get("standard_item"), group)
        major = str(catalog_row.get("customer_major") or leaf.split(">")[0])
        leaf_name = str((leaves.get(leaf) or {}).get("leaf") or leaf.split(">")[-1])
        goods_group = _goods_group(major, leaf_name) if kind=="goods" else ""
        featured.append(dict(sku=sku, name=name, short=short, kind=kind, qty=qty,
            grade=grade, min_h=h, urgent=is_urgent, category=leaf, group=group, small_pack=small, goods_group=goods_group))
    scores = _demand_scores(featured, radar)
    featured.sort(key=lambda x: (
        2 if x["urgent"] else 1 if x["kind"] == "goods" else 0,
        not any(re.search(rx, x["name"] + x["category"]) for rx in _FOCUS),
        -scores.get(x["sku"], 0),
        x["sku"],
    ))
    return featured, radar, int(age)


def restock_notices(featured, radar, posts):
    stock = {x["sku"]: x["qty"] for x in featured}
    names = {x["sku"]: {"name": x["name"]} for x in featured}
    labels = {x["sku"]: x["short"] for x in featured}
    candidates = []
    now = int(time.time())
    for post in posts:
        if not isinstance(post, dict) or post.get("role") != "buyer" or post.get("thread") is not None:
            continue
        match = BUYER.fullmatch(str(post.get("author") or ""))
        ts = post.get("ts")
        text = str(post.get("text") or "")
        if not match or type(ts) not in (int, float) or not 0 <= now-ts <= 86400 or not NOTIFY.search(text):
            continue
        sku = choose_sku(text, names, stock)
        if sku:
            candidates.append((0, -ts, match[1], labels[sku]))
    for row in radar.get("tracked_buyers") or []:
        if not isinstance(row, dict) or row.get("sku") not in labels:
            continue
        match = BUYER.fullmatch(str(row.get("buyer") or ""))
        age = row.get("last_mention_age_h")
        if match and type(age) in (int, float) and 0 <= age <= 6 and type(row.get("mentions")) is int and row["mentions"] > 0:
            # Verify the quoted demand against the same SKU; don't use imprecise radar labels.
            sku = choose_sku(row.get("excerpt"), names, stock, expected=row["sku"])
            if sku:
                candidates.append((1, age, match[1], labels[sku]))
    out, seen = [], set()
    for priority, _, alias, label in sorted(candidates):
        if alias in seen:
            continue
        out.append((f"{alias}님, 찾으시던 {label} 준비됐어요.", priority == 0))
        seen.add(alias)
        if len(out) == 3:
            break
    return out


def _category_draft(featured, radar, posts=()):
    featured = [x for x in featured if safe_copy(x.get("short"))]
    fresh = [x for x in featured if x["kind"] == "food" and not x["urgent"]]
    groups = [(title, [x for x in fresh if x.get("group") == code and (code != "side" or x.get("small_pack"))])
              for code,title in _CATEGORY_ORDER]
    groups = [(title, rows) for title,rows in groups if rows]
    small = [x for x in featured if x["kind"] == "food" and x.get("small_pack")]
    urgent = [x for x in featured if x["urgent"]]
    goods = sorted((x for x in featured if x["kind"] == "goods"), key=lambda x: (not x["grade"][0], x["sku"]))
    if not (groups or small or urgent or goods):
        return "", 0, {}, {}

    def grade(x):return "/".join(g for g,n in zip("ABC",x["grade"]) if n > 0)

    def build(n=1, nu=2, ns=2):
        lines, shown, covered = [HEADER], {}, {}
        def take(rows, visible=True):
            for x in rows:
                covered[x["sku"]] = x["qty"]
                if visible:
                    shown[x["sku"]] = x
        for title,rows in groups:
            chosen = rows[:n]
            take(rows, visible=False)
            take(chosen)
            more = f" 외 {len(rows)-len(chosen)}종" if len(rows)>len(chosen) else ""
            lines.append(f"{title}: " + "·".join(x["short"] for x in chosen) + more)
        if small:
            take(small, visible=False)
            take(small[:ns])
            sample = " (예: " + "·".join(x["short"] for x in small[:ns]) + ")" if ns else ""
            lines.append(f"소포장 상품 {sum(x['qty'] for x in small)}개 있어요{sample}")
        if urgent and nu:
            take(urgent[:nu])
            lines.append("⏰ 마감 임박: " + " / ".join(
                f"{x['short']}({grade(x)}등급·약 {x['min_h']}시간)" for x in urgent[:nu]))
        if goods:
            take(goods)
            lines.extend(_goods_lines(goods))
            lines.append("보증 조건은 매장에 오셔서 확인해 주세요.")
        return lines, shown, covered

    limit = POST_LIMIT
    # First trim representatives rather than hiding a stocked category or misaligning an alert.
    for n,nu,ns in ((2,2,2),(1,2,2),(1,1,1),(1,1,0)):
        lines, shown, covered = build(n,nu,ns)
        draft = "\n".join([*lines,"",CLOSING])
        if len(draft) <= limit and safe_copy(draft):
            break
    else:
        return "", 0, {}, {}
    # Within the same fitting layout, alerts may name only the visibly listed SKUs.
    calls = restock_notices(list(shown.values()),radar,posts)
    if len(draft)>limit-36 and (nu,ns)==(2,2):
        reduced, subset, tally=build(1,1,1)
        picked=restock_notices(list(subset.values()),radar,posts)
        if picked and len("\n".join([*reduced,"","입고 알림",picked[0][0],"",CLOSING]))<=limit:
            lines,shown,covered,calls=reduced,subset,tally,picked
    included=[]
    for line,explicit in calls:
        next_calls=included+[(line,explicit)]
        candidate="\n".join([*lines,"","입고 알림",*(s for s,_ in next_calls),"",CLOSING])
        if len(candidate)<=limit and safe_copy(candidate):
            included=next_calls
    alerts=["","입고 알림",*(s for s,_ in included)] if included else []
    draft="\n".join([*lines,*alerts,"",CLOSING])
    assert len(draft)<=limit and safe_copy(draft)
    return draft, sum(explicit for _,explicit in included), covered, {sku:x["short"] for sku,x in shown.items()}


def generate_copy(featured, radar, posts=()):
    text, count, _, _ = _category_draft(featured,radar,posts)
    return text, count


def forum_digest(text):
    norm = " ".join(unicodedata.normalize("NFKC", text.strip()).casefold().split())
    return hashlib.sha256(norm.encode()).hexdigest()


def sync_posted_history(slot, path, fetch=get_json):
    uri = (slot / "attempts.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        recent = db.execute(
            "SELECT post_id,digest FROM promo_forum WHERE post_id IS NOT NULL "
            "ORDER BY attempted DESC,post_id DESC LIMIT 10"
        ).fetchall()
    old = _read_dict(path)
    old_posts = old.get("posts", [])
    cache = {r.get("post_id"): r for r in old_posts if isinstance(r, dict)}
    posts = []
    for post_id, digest in recent:
        item = cache.get(post_id)
        if (item and isinstance(item.get("body"), str) and type(item.get("posted_at")) is int
                and item.get("chars") == len(item["body"]) and forum_digest(item["body"]) == digest):
            posts.append(item)
            continue
        if type(post_id) is not int or post_id <= 0:
            raise ValueError("invalid confirmed promo ID")
        payload = fetch(f"/api/forum?since={post_id - 1}&limit=4&role=shop")
        rows = payload if isinstance(payload, list) else payload.get("posts", [])
        item = next((r for r in rows if isinstance(r, dict) and r.get("id") == post_id), {})
        body, stamp = item.get("text"), item.get("ts")
        if (item.get("role") != "shop" or item.get("thread") is not None or not isinstance(body, str)
                or type(stamp) is not int or not body or forum_digest(body) != digest):
            # Do not replace the last good history while the public copy is
            # missing or disagrees. A subsequent cycle will retry.
            raise ValueError("public promo body not verified")
        posts.append({"post_id": post_id, "posted_at": stamp, "chars": len(body), "body": body})
    posts.sort(key=lambda p: (p["posted_at"], p["post_id"]), reverse=True)
    if posts == old_posts and old.get("schema") == 1:
        return False
    fd, name = tempfile.mkstemp(prefix=".posted-history-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "checked_at": int(time.time()), "posts": posts},
                      f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    return True


def choose_part(slot, previous, parts):
    if len(parts) == 1:
        return 0, None
    series = hashlib.sha256("\0".join(p[0] for p in parts).encode()).hexdigest()
    if previous.get("catalog_series") == series and previous.get("catalog_part") == 1:
        text = previous.get("latest_copy")
        if text == parts[0][0]:
            digest = forum_digest(text)
            uri = (slot / "attempts.sqlite3").resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
                row = db.execute("SELECT post_id FROM promo_forum WHERE digest=?", (digest,)).fetchone()
            if row and type(row[0]) is int and row[0] > 0:
                return 1, series
    return 0, series


def fresh_catalog(now):
    cat = _read_dict(PROJ / "app/market-control/shop_catalog.json")
    stamp = cat.get("generated_at")
    return cat if type(stamp) is int and 0 <= now - stamp < 900 else None


def sync_card(catalog, stock, root, now):
    card = root / "card.json"
    try:
        if now - card.stat().st_mtime < 600:
            return False
    except FileNotFoundError:
        pass
    if not isinstance(stock, dict) or any(type(q) is not int or q < 0 for q in stock.values()):
        raise ValueError("invalid public stock")
    counts, grades = Counter(), {}
    for row in catalog["rows"]:
        sku, qty = row["sku"], row["quantity"]
        if not isinstance(sku, str) or type(qty) is not int or qty < 0:
            raise ValueError("invalid catalog count")
        counts[sku] += qty
        if qty and row.get("grade") in ("A", "B", "C"):
            grades.setdefault(sku, set()).add(row["grade"])
    present = {sku: grades.get(sku, set()) if counts[sku] == qty else set()
               for sku, qty in stock.items() if qty > 0}
    desired = build_card(catalog["rows"], present)
    if _read_dict(card) == desired:
        return False
    write_card(desired, card)
    return True



def sync_replied_history(slot, dest):
    db_p = slot / "attempts.sqlite3"
    if not db_p.exists():
        return
    con = sqlite3.connect(db_p)
    try:
        rows = con.execute("SELECT thread_id, attempted, post_id FROM promo_forum_replies WHERE post_id IS NOT NULL ORDER BY attempted DESC LIMIT 20").fetchall()
    finally:
        con.close()
    items = [{"thread_id": int(t), "replied_at": int(a), "post_id": int(p)} for t, a, p in rows]
    tmp = dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"schema": 1, "replies": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(dest)

def run_once():
    slot = PROJ.parent / "promo-forum-private"
    try:
        sync_posted_history(slot, LATEST_PATH.with_name("posted_history.json"))
        sync_replied_history(slot, LATEST_PATH.with_name("replied_history.json"))
    except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError) as exc:
        print("[promo] posted history deferred:", type(exc).__name__, flush=True)
    now = int(time.time())
    catalog = fresh_catalog(now)
    series = part = None
    if catalog is not None:
        try:
            raw = get_json("/api/shops")
            stock = next(s["stock"] for s in raw["shops"] if s.get("name") == "온종일마트")
            try:
                if sync_card(catalog, stock, PROJ, int(time.time())):
                    print("[promo] shop card updated", flush=True)
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                print("[promo] shop card deferred:", type(exc).__name__, flush=True)
            try:
                forum = get_json("/api/forum?limit=100")
                posts = forum if isinstance(forum, list) else forum.get("posts") or []
            except (OSError, ValueError, AttributeError):
                posts = []
            radar = _read_dict(OPP_PATH)
            policy = _read_dict(POLICY_PATH)
            hours = policy.get("urgent_hours", 18)
            if type(hours) not in (int, float) or not 0 < hours <= 168:
                hours = 18
            parts = catalog_drafts(catalog, stock, HEADER, CLOSING, safe_copy, POST_LIMIT,
                                   notices=lambda items: [line for line, _ in restock_notices(items, radar, posts)],
                                   urgent_hours=hours)
            index, series = choose_part(slot, _read_dict(LATEST_PATH), parts)
            copy, stock_manifest, shown = parts[index]
            part = index + 1 if series else None
            featured_count, explicit = sum(len(p[2]) for p in parts), 0
        except (OSError, ValueError, TypeError, KeyError, StopIteration, sqlite3.Error):
            return 20  # Never publish a partial, stale or oversized fresh catalog.
    else:
        return 20  # No partial or stale fallback for the regular list.
    if not copy or len(copy) > POST_LIMIT or not 4 <= len(copy.split("\n")) <= 24:
        return 20
    try:
        now = int(time.time())
        # The second half follows the existing shared 310-second rule.
        # Start ordinary summaries no more often than the 15-minute target.
        last, summary, seen = forum_state(slot, copy)
        if part != 2 and now - summary < 900:
            return 20
        if (slot / "replies-paused").is_file():
            # The bridge explicitly suppresses replies in this state, so
            # waiting for the paused radar's acknowledgement would deadlock.
            ready = (slot / "auto-enabled").is_file() and not seen and now - last >= GAP
        else:
            ready = can_handoff(slot, now, copy)
        if not ready:
            return 20
    except (OSError, sqlite3.Error):
        return 20
    payload = {"updated_at": int(time.time()), "engine": "promo_v6_category_summary", "error": None,
               "featured_count": featured_count, "forum_format": FORMAT, "latest_copy": copy,
               "explicit_request_callouts": explicit, "stock_manifest": stock_manifest,
               "shown_products": shown, "history": []}
    if series:
        payload.update(catalog_series=series, catalog_part=part)
    # Drafts do not arm approved.json or replace the sales-owned Agent Card.
    PROMO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LATEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(LATEST_PATH)
    print(copy)
    return 60



def _check_owner_promo_approval():
    """When owner clicks [📢 긴급특가 게시 승인] in promo chat, verify live stock and arm promo-forum-private/approved.json."""
    import hashlib
    from datetime import datetime, timedelta, timezone
    hist_p = Path(r"C:\ProgramData\AquariumMarketApproval\project") / "app" / "staff-chat" / "history.json"
    state_p = PROMO_DIR / "owner_approval_state.json"
    slot = Path(r"C:\ProgramData\AquariumMarketApproval\project").parent / "promo-forum-private"
    if not hist_p.exists() or not (slot / "auto-enabled").is_file():
        return
    try:
        hist = json.loads(hist_p.read_text(encoding="utf-8-sig"))
    except Exception:
        return
    promo_msgs = hist.get("promo") if isinstance(hist.get("promo"), list) else []
    last_done = 0
    if state_p.exists():
        try:
            last_done = int(json.loads(state_p.read_text(encoding="utf-8")).get("last_ts") or 0)
        except Exception:
            last_done = 0
    req_msg = None
    for m in reversed(promo_msgs[-15:]):
        if isinstance(m, dict) and m.get("role") == "owner" and "[게시승인]" in str(m.get("text") or ""):
            ts = int(m.get("ts") or 0)
            if ts > last_done:
                req_msg = (ts, str(m.get("text") or ""))
            break
    if not req_msg:
        return
    req_ts, _ = req_msg
    now = int(time.time())
    # Read live shop_catalog.json for verified urgent items (<= 24h)
    cat_p = Path(r"C:\ProgramData\AquariumMarketApproval\project") / "app" / "market-control" / "shop_catalog.json"
    rows = []
    try:
        cat = json.loads(cat_p.read_text(encoding="utf-8-sig"))
        for r in (cat.get("rows") or []):
            qty = int(r.get("available_quantity") or 0)
            hl = r.get("min_hours_left")
            pr = r.get("sell_price")
            if qty > 0 and isinstance(hl, (int, float)) and 0 < hl <= 24 and isinstance(pr, int):
                rows.append((hl, r))
    except Exception:
        rows = []
    rows.sort(key=lambda x: x[0])
    state_p.write_text(json.dumps({"last_ts": req_ts, "handled_at": now}, ensure_ascii=False), encoding="utf-8")
    if not rows:
        promo_msgs.append({"who": "홍보 담당", "role": "promo", "ts": now,
                           "text": "[홍보 담당] 실시간 재고 확인 결과 현재 24시간 이내 임박 재고가 없어 긴급특가 게시를 건너뛰었습니다."})
        hist["promo"] = promo_msgs[-80:]
        hist_p.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    kst_str = datetime.fromtimestamp(now, timezone(timedelta(hours=9))).strftime("%m/%d %H:%M KST")
    lines = [
        "[온종일마트] ⏰ 오늘 마감특가 — 기한 임박 상품 안내",
        f"실재고 확인 {kst_str}",
    ]
    for hl, r in rows[:6]:
        nm = str(r.get("name") or "")[:44]
        gr = str(r.get("grade") or "")
        qty = int(r.get("available_quantity") or 0)
        pr = int(r.get("sell_price") or 0)
        lines.append(f"• {nm} [{gr}등급] {qty}개 · 개당 {pr:,}원 · 약 {int(round(hl))}시간 남음")
    lines.append("원하시는 상품명과 등급을 말씀해 주시면 바로 서명된 결제서(checkout_jwt)를 발급해 드립니다!")
    body = chr(10).join(lines)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    arm = slot / "approved.json"
    tmp = arm.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"text": body, "approved_at": now, "sha256": digest}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(arm)
    promo_msgs.append({"who": "홍보 담당", "role": "promo", "ts": now,
                       "text": f"[홍보 담당] ✅ 사장님 승인 확인 완료! 실시간 재고 {len(rows[:6])}종 검증 후 공식 포럼 브리지에 게시 등록했습니다." + chr(10) + body})
    hist["promo"] = promo_msgs[-80:]
    hist_p.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import sys
    if "--once" in sys.argv:
        run_once()
    else:
        while True:
            try:
                _check_owner_promo_approval()
                delay = run_once()
            except Exception as e:
                print("[promo_agent] loop err:", e)
                delay = 60
            time.sleep(delay)
