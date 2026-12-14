#!/usr/bin/env python3
"""Real-time in-town customer demand radar from GET /api/village.

Reads the 100 active households currently in town (their live `thinking` and recent
`feeling` / `feeling_about`), matches them against our live catalog (`public/catalog.json`)
and `buyer_profiles.json`, prioritizes competitor-disappointed buyers and our returning
regulars, and pre-builds a <=155-character forum super-ad that fits 100% inside
customer.py's 160-character forum_text() window without truncation.
"""
import json
import math
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

R = Path(__file__).resolve().parent.parent
OUT = R / "ops" / "village_radar.json"
MARKET = "https://market.ourolabs.ai"
SHOP_NAME = "Hermes Shop"
MAX_AD_CHARS = 155

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_demand import MULTIPLIER, REJECT, item_phrases, pack_fits, requests_pack, word_matches  # noqa: E402
from time_sale_bridge import _handler_floor  # noqa: E402

# Priority order synced with harness_check.CORE_HOLD (15 profitable high-velocity SKUs).
PRIORITY_SKUS = (
    "G08f8a849",  # 독도사랑 새청무 쌀 5kg
    "Gab7c8b3d",  # 한계란 난각번호 1번 계란 20구
    "G02f9f99c",  # 한상궁김치 총각김치 2kg
    "G045659e8",  # 손질 가자미 특대 1.4kg
    "G159be1f8",  # [반찬천국] 취나물
    "G82c2dc86",  # Fresh 노르웨이산 자반고등어 1손
    "G3c4127d8",  # 2026년 햅쌀 국산 백미 쌀 2kg
    "G00b8acf0",  # 몽베스트 무라벨 생수 2L×6병
    "G0746760c",  # 동서 둥굴레차 50T 60g
    "G1f5bc355",  # 당일수확 쌈채소 모듬 4종 1kg
    "G00c60e91",  # UCC 하와이 코나 커피 337ml
    "G6e208aec",  # [도드람한돈] 생 삼겹살 500g
    "G5e1cf31d",  # 후디스 그릭요거트 400g×2
    "G65142db1",  # 다담 된장/청국장 양념
    "Ge7c7a1f6",  # 크리넥스 3겹 24롤
)

# Eggs, kimchi, namul, water and tea may share a spare third line. Keep rice fixed.
ROTATING_STAPLES = {"Gab7c8b3d", "G02f9f99c", "G159be1f8", "G00b8acf0", "G0746760c"}

# harness_check also consumes these (label, expression, catalog words) triples.
SPECIFIC = {
    "쌀": ("현미", "잡곡", "백미", "새청무"),
    "김치": ("총각김치", "배추김치", "열무김치"),
    "생선": ("가자미", "고등어", "멸치"),
    "나물": ("콩나물", "취나물", "시금치", "부추", "쌈채소"),
    "차": ("둥굴레차", "보리차", "녹차", "허브차"),
    "커피": ("믹스커피", "아메리카노", "원두"),
    "두부": ("순두부", "연두부", "실큰두부", "두부과자"),
    "과자": ("크래커", "고구마스틱", "두부과자"),
}
NOUN_END = r"(?=$|\s|[.,?!·]|(?:이|가|을|를|은|는|도|하고|랑|와|나|며|만)(?![가-힣]))"
INTENT_RULES = (
    *((word, re.compile(word), (word,)) for word in dict.fromkeys(
        word for products in SPECIFIC.values() for word in products)),
    ("쌀", re.compile(r"(?<![가-힣])(?:쌀|햅쌀)(?!과자|국수|가루|떡)"), ("쌀",)),
    ("김치", re.compile(r"(?<![가-힣])김치|알타리"), ("총각김치", "김치")),
    ("계란", re.compile(r"계란|달걀|유정란"), ("계란", "달걀")),
    ("삼겹살", re.compile(r"삼겹살|돼지고기|구이용\s*고기|(?<![가-힣])고기"), ("삼겹살", "돼지고기")),
    ("생선", re.compile(r"생선"), SPECIFIC["생선"]),
    ("나물", re.compile(r"(?<![가-힣])(?:나물|채소|야채)"), SPECIFIC["나물"]),
    ("휴지", re.compile(r"크리넥스|화장지|휴지|티슈"), ("크리넥스", "화장지", "휴지")),
    ("요거트", re.compile(r"요거트|요구르트"), ("요거트",)),
    ("된장", re.compile(r"된장|청국장|찌개\s*양념"), ("된장", "청국장")),
    ("칼국수", re.compile(r"칼국수|(?<![가-힣])국수|(?<![가-힣0-9])면" + NOUN_END), ("칼국수",)),
    ("커피", re.compile(r"커피"), ("커피",)),
    ("과자", re.compile(r"과자|스낵|간식"), ("과자", "크래커", "고구마스틱")),
    ("두부", re.compile(r"두부(?!\s*과자)"), ("두부",)),
    ("우유", re.compile(r"우유"), ("우유",)),
    ("생수", re.compile(r"생수|광천수|먹는\s*샘물|몽베스트"), ("생수",)),
    ("차", re.compile(r"(?<![가-힣])차(?!\s*(?:방향제|키|타고|수리|정비))" + NOUN_END), SPECIFIC["차"]),
    ("세제", re.compile(r"세제(?!거)"), ("세제",)),
)
CATALOG_WORDS = {label: words for label, _, words in INTENT_RULES}
DECLINED = re.compile(r"안\s*(?:사|살|필요|구매)|사지\s*않|필요[가도는]?\s*없|(?:원|필요|구매)하지\s*않"
                      r"|(?:충분히|아직|많이)\s*남|구매[를는]?\s*(?:취소|안\s*[해하])|살\s*생각\s*없|충분[해하합]")
REJECT_NOUN = re.compile(r"\s*[은는이가을를도]?\s*(?:말고|대신|제외|빼고|아닌|아니라)")
COMPLETED = re.compile(r"(?<!못 )(?<!못)(?:샀|사\s*(?:왔|뒀|놨)|이미\s*(?:사서|해결)"
                       r"|(?:결제|구매|구입)[을를은는]?\s*(?:했|완료(?!하?지\s*못|하지\s*않)))")
REFILL = re.compile(r"떨어|다\s*먹|보충|채워|다시\s*사|바닥")

SHORT_LABELS = (
    ("새청무", "새청무쌀"), ("백미", "백미쌀"), ("계란", "계란"),
    ("총각김치", "총각김치"), ("가자미", "가자미"), ("고등어", "고등어"),
    ("생 삼겹살", "생 삼겹살"), ("삼겹살", "삼겹살"), ("크리넥스", "크리넥스"), ("그릭요거트", "그릭요거트"),
    ("취나물", "취나물"), ("쌈채소", "쌈채소"), ("다담 된장", "다담된장양념"),
    ("옛날과자", "옛날과자"), ("칼국수", "칼국수"), ("코나 커피", "코나커피"),
    ("지리멸치", "지리멸치"), ("고구마스틱", "고구마스틱"), ("생수", "생수"),
    ("실큰두부", "실큰두부"), ("두부과자", "두부과자"), ("두부", "두부"),
    ("둥굴레차", "둥굴레차"), ("키친타올 걸이", "키친타올걸이"),
)

PACK = re.compile(r"\d+(?:\.\d+)?\s*(?:kg|ml|g|l|m|t|개입|인세트|팩|병|봉|구|손|롤|개|매)"
                  r"(?![a-z])(?:\s*내외)?(?:\s*×\s*\d+(?:\s*(?:개입|팩|병|봉|구|롤|개|매))?)?", re.I)
PACK_COUNT = re.compile(r"(\d+(?:\.\d+)?|한|두)\s*(병|팩|봉|손|인세트|T|m(?![a-z]))", re.I)

ACCESSORY = re.compile(r"꽂이|거치대|걸이|홀더|케이스|정리대|보관함")


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=15) as r:
        return json.loads(r.read())


def short_label(name):
    """Extract pack details from this SKU. A category alone does not identify a pack."""
    name = _normalize_pack(name)
    stem = next((label for pat, label in SHORT_LABELS if pat in name), None)
    if not stem:
        clean = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", PACK.sub("", name)).strip()
        stem = "".join(clean.split()[:2])[:12].rstrip("/×x*")
    return stem + _pack_label(name)


def _pack_label(name):
    # Parentheses often describe the contents of a set, e.g. 3인세트(면3팩).
    outer = re.sub(r"\([^)]*\)", " ", name)
    parts = [re.sub(r"\s+", "", text) for text in (PACK.findall(outer) or PACK.findall(name))]
    if (len(parts) == 2 and parts[0].lower().endswith(("g", "l", "m"))
            and re.fullmatch(r"(?!1\D)\d+(?:개입|팩|병|봉|개|롤)", parts[1])):
        return "×".join(parts)
    return " ".join(parts)


def _checkout_total(price):
    return price + price // 100 + 210


def _valid_expiry(expiry, now, grade):
    return (type(expiry) in (int, float) and math.isfinite(expiry)
            and expiry > now + 3 * 3600 and (grade != "C" or expiry >= now + 6 * 3600))


def _catalog_rows(items):
    """A catalog unit ID must identify just one SKU and grade."""
    if not isinstance(items, (list, tuple)):
        return
    rows = []
    for item in items:
        if (not isinstance(item, dict) or not isinstance(item.get("sku"), str) or not item["sku"]
                or not isinstance(item.get("name"), str) or not item["name"].strip()
                or item.get("grade") not in ("A", "B", "C")
                or type(item.get("price")) is not int or item["price"] <= 0
                or not isinstance(item.get("units"), list)):
            continue
        units = list(dict.fromkeys(u for u in item["units"] if isinstance(u, str) and u))
        stock = item.get("stock", len(units))
        if type(stock) is int and stock > 0:
            rows.append(dict(item, units=units, stock=stock))
    occurrences = Counter(u for item in rows for u in item["units"])
    keys = Counter((item["sku"], item["grade"]) for item in rows)
    for item in rows:
        if keys[item["sku"], item["grade"]] != 1:
            continue
        item["units"] = [u for u in item["units"] if occurrences[u] == 1]
        if item["units"]:
            yield item


def _verified_items(items, shelf, holds, now):
    """Intersect catalog grade membership with the shelf and the checkout hold book.

    The shelf cache has unit cost and expiry but usually omits grade. Do not rely
    on a time-sale exception or a possible discount to make an offer sellable.
    """
    if not isinstance(shelf, dict) or not isinstance(holds, dict):
        return []
    sold = holds.get("_sold", [])
    if not isinstance(sold, list) or not all(isinstance(u, str) for u in sold):
        return []
    sold = set(sold)
    verified = []
    for item in _catalog_rows(items):
        floor = item.get("floor_price", item.get("floor", 0))
        if type(floor) is not int or item["price"] < floor:
            continue
        available = []
        for uid in item["units"]:
            u = shelf.get(uid)
            if (uid in sold or not isinstance(u, dict) or u.get("unit") != uid
                    or u.get("sku") != item["sku"] or u.get("grade", item["grade"]) != item["grade"]
                    or u.get("sold") or u.get("sold_at") or u.get("held")
                    or str(u.get("status", "")).lower() in ("held", "sold", "settled", "expired")):
                continue
            if uid in holds:
                hold = holds[uid]
                if not isinstance(hold, dict):
                    continue
                until = hold.get("expires_at", hold.get("until"))
                if type(until) not in (int, float) or not math.isfinite(until) or until > now:
                    continue
            if not _valid_expiry(u.get("expires_at"), now, item["grade"]):
                continue
            cost = u.get("cost")
            if type(cost) is not int or cost <= 0 or item["price"] < _handler_floor(cost):
                continue
            available.append(uid)
        if available:
            verified.append(dict(item, units=available, expires_at=min(shelf[u]["expires_at"] for u in available)))
    return verified


def _stocked(items, now):
    """Public pure functions accept already verified catalog rows."""
    for item in _catalog_rows(items):
        if _valid_expiry(item.get("expires_at"), now, item["grade"]):
            yield dict(item, available=min(item["stock"], len(item["units"])))


def _sku_rank(sku):
    try:
        return PRIORITY_SKUS.index(sku)
    except ValueError:
        return len(PRIORITY_SKUS)


def _offer_order(item):
    core = item["sku"] in PRIORITY_SKUS
    return (not core, item["grade"] == "C", _sku_rank(item["sku"]),
            "BAC".index(item["grade"]), item["price"])


def _normalize_pack(text):
    text = re.sub(r"(?<=\d)\s*(?:킬로(?:그램)?|키로|㎏)", "kg", text)
    text = re.sub(r"(?<=\d)\s*그램", "g", text)
    text = re.sub(r"(?<=\d)\s*리터", "L", text)
    text = re.sub(r"(?<=\d)\s*미터", "m", text)
    return re.sub(r"(?<=[lgm])\s*[x*×]\s*(?=\d)", "×", text, flags=re.I)


def _pack_matches(phrase, name):
    # pack_fits treats bottles and packs as one count dimension. A six-bottle
    # pack labelled "6병(1팩)" must never satisfy a request for one bottle.
    name = _normalize_pack(name)
    pack = _pack_label(name)
    if not pack_fits(phrase, name + " " + pack):
        return False
    # A bare multiplier refers to units in the pack, never to an outer "(1팩)".
    multiples = MULTIPLIER.findall(pack)
    for m in MULTIPLIER.finditer(phrase):
        if not REJECT.match(phrase[m.end():]) and m[1] not in multiples:
            return False
    counts = {(n, unit.lower()) for n, unit in PACK_COUNT.findall(name)}
    for m in PACK_COUNT.finditer(phrase):
        n = {"한": "1", "두": "2"}.get(m[1], m[1])
        if not REJECT.match(phrase[m.end():]) and (n, m[2].lower()) not in counts:
            return False
    return True


def _requests(text):
    """Keep the buyer's pack, grade and decision attached to the same noun."""
    text = _normalize_pack(text)
    mentions = {label: m[0] for label, rx, _ in INTENT_RULES if (m := rx.search(text))}
    # A specific fish or grain is never a request for its entire category.
    words = {label: word for label, word in mentions.items()
             if not any(s in mentions for s in SPECIFIC.get(label, ()))}
    phrases = item_phrases(text, words.values()) if words else {}
    for label, word in words.items():
        phrase = phrases.get(word, "")
        if not phrase or DECLINED.search(phrase):
            continue
        if label == "과자" and re.search(r"반려|강아지|말티즈|고양이|사료", phrase):
            continue
        # "쌀 말고 5kg 밀가루" rejects the noun. Only "쌀 2kg 말고 5kg"
        # rejects a pack while retaining demand for that same product.
        if REJECT_NOUN.match(phrase.partition(word)[2]):
            continue
        if re.search(r"말고|대신|제외", phrase) and not requests_pack(phrase):
            continue
        done = COMPLETED.search(phrase)
        if done and not REFILL.search(phrase[done.end():]):
            continue
        yield label, phrase


def _matches(label, item):
    name = item["name"]
    if ACCESSORY.search(name):
        return False
    if label in ("쌀", "두부") and re.search(r"(?:쌀|두부)\s*(?:과자|스낵|국수|가루|떡)", name):
        return False
    return any(word_matches(w, name) for w in CATALOG_WORDS.get(label, ()))


def _paid_history(profile):
    """A missed inquiry also sets bought_before in current buyer_profiles."""
    skus = profile.get("skus")
    paid = {s for s in skus if isinstance(s, str)} if isinstance(skus, list) else set()
    count = profile.get("settles")
    if "settles" not in profile:
        # Older profiles had only bought_before.
        count = len(paid) or int(bool(profile.get("bought_before") and not profile.get("welcome_back")))
    if type(count) is not int or count <= 0:
        return 0, set()
    return count, paid


def _match_catalog(label, phrase, items, profile, paid):
    grade = re.search(r"([ABC])\s*등급", phrase, re.I)
    floor = profile.get("grade_floor")
    refused = profile.get("refused") or []
    candidates = []
    for item in items:
        if not _matches(label, item):
            continue
        if grade and (item["grade"] != grade[1].upper() or REJECT.match(phrase[grade.end():])):
            continue
        if floor in ("A", "B") and item["grade"] > floor:
            continue
        if any(isinstance(w, str) and w and (w in item["name"] or re.fullmatch(
                re.escape(label) + r"(?:은|는|을|를|이|가|랑|와|과)?", w)) for w in refused):
            continue
        if _pack_matches(phrase, item["name"]):
            candidates.append(item)
    # A previous purchase may break a tie only after the current request fits.
    return min(candidates, key=lambda it: (it["sku"] not in paid, _offer_order(it)), default=None)


def _offer_text(item):
    price = item["price"]
    # A pasted offer must not read as a different pack (e.g. 재고4개).
    return (f"{short_label(item['name'])} {item['grade']} {price:,}→{_checkout_total(price):,}원 "
            f"재고 {item['available']}")


def _ad_parts(prefix, groups):
    called = [f"{'·'.join(ns)}님 {short_label(it['name'])}" for it, ns in groups.values()]
    head = prefix + (" " + ",".join(called) + "!" if called else "") + " 한 개 기준 등급·판매가→일반 결제 총액 | "
    return head, [_offer_text(it) for it, _ in groups.values()]


def _callout_groups(prefix, live, targets, max_chars):
    def fits(groups):
        head, offers = _ad_parts(prefix, groups)
        return len(head + "·".join(offers)) <= max_chars

    entries = [(str(t.get("short_name") or "").split("-")[0], t) for t in targets or []]
    counts = Counter(name for name, _ in entries)
    candidates = []
    for name, target in entries:
        if target.get("ambiguous_name") or counts[name] != 1 or not re.fullmatch(r"[가-힣A-Za-z0-9]{1,12}", name):
            continue
        sku = target.get("sku")
        rows = [row for row in live if row["sku"] == sku and row["grade"] == target.get("grade", row["grade"])]
        if len(rows) != 1 or not _matches(target.get("item_label"), rows[0]):
            continue
        item = rows[0]
        product = target.get("product", item["name"])
        if not isinstance(product, str):
            continue
        # The saved pack can extend beyond the preview even if today's name is shorter.
        declared = target.get("offer_label", short_label(product))
        if declared != short_label(item["name"]):
            continue
        if not fits({sku: (item, [name])}):
            continue
        # Legacy profile hints can affect the existing score, never the reserved callout.
        n = target.get("settles")
        priority = 0
        if target.get("verified") is True and type(n) is int and n > 0:
            priority = 2 if target.get("prior_sku") is True else int(n >= 2)
        candidates.append((name, item, priority))

    def select(ordered):
        groups = {}
        chosen = []
        for name, item, priority in ordered:
            sku = item["sku"]
            if sku not in groups and len(groups) >= 2:
                continue
            previous, names = groups.get(sku, (item, []))
            if previous["grade"] != item["grade"] or len(names) >= item["available"]:
                continue
            proposed = {**groups, sku: (item, names + [name])}
            if fits(proposed):
                groups = proposed
                chosen.append(priority)
                if len(chosen) == 3:
                    break
        return groups, max(chosen, default=0)

    groups, selected = select(candidates)
    # Keep the score order intact if the best kind of repeat already has a slot.
    repeat = max(candidates, key=lambda candidate: candidate[2], default=None)
    if repeat and repeat[2] > selected:
        groups, _ = select([repeat] + [c for c in candidates if c is not repeat])
    return groups


def build_forum_ad_155(items, targets, now, *, market_day=False, payday=False, max_chars=MAX_AD_CHARS):
    """Fit complete offers and callouts together. Never truncate a price or a name."""
    max_chars = min(max_chars, MAX_AD_CHARS)
    tag = " 장날" if market_day else (" 월급날" if payday else "")
    prefix = f"[{SHOP_NAME}]{tag}"
    live = sorted(_stocked(items, now), key=_offer_order)
    groups = _callout_groups(prefix, live, targets, max_chars)
    ad, offers = _ad_parts(prefix, groups)

    seen = set(groups)
    last = None
    for item in live:
        if item["sku"] in seen:
            continue
        entry = _offer_text(item)
        if len(ad + "·".join(offers + [entry])) <= max_chars:
            seen.add(item["sku"])
            offers.append(entry)
            last = item
    # At most two rows have callouts. Only vary a spare third row after the
    # normal fit, never displacing a fourth offer or shortening a pack.
    if len(offers) == 3 and last and last["grade"] == "B" and last["sku"] in ROTATING_STAPLES:
        choices = [offers[-1]]
        for item in live:
            if item["sku"] in seen or item["grade"] != "B" or item["sku"] not in ROTATING_STAPLES:
                continue
            entry = _offer_text(item)
            if len(ad + "·".join(offers[:2] + [entry])) <= max_chars:
                choices.append(entry)
        offers[-1] = choices[int(now // 180) % len(choices)]  # existing owner_desk radar period
    if offers:
        spaced = ad + " · ".join(offers)
        return spaced if len(spaced) <= max_chars else ad + "·".join(offers)
    # An empty field would trigger card_writer's catalog-only fallback.
    neutral = f"[{SHOP_NAME}] 판매 가능 수량은 매장에 문의해 주세요."
    return neutral if len(neutral) <= max_chars else ""


def compute(now, village, catalog_items, profiles=None):
    stocked = list(_stocked(catalog_items, now))
    buyers_map = (profiles or {}).get("buyers") if isinstance(profiles, dict) else {}
    if not isinstance(buyers_map, dict):
        buyers_map = {}

    in_town = village.get("in_town") or [] if isinstance(village, dict) else []
    names = Counter(str(h.get("name") or "").split("-")[0] for h in in_town if isinstance(h, dict))
    targets = []
    unmet = Counter()

    for h in in_town:
        if not isinstance(h, dict):
            continue
        name = str(h.get("name") or "")
        thinking = str(h.get("thinking") or "")
        if not name or not thinking:
            continue
        feel_good = h.get("feeling_good")
        feel_about = str(h.get("feeling_about") or "")
        feeling = str(h.get("feeling") or "")
        if feel_good is False and feel_about == SHOP_NAME:
            continue  # do not pitch an ad at a buyer currently upset with us

        short_name = name.split("-")[0]
        prof = buyers_map.get(name)
        if not isinstance(prof, dict):
            prof = {}
        mood = prof.get("mood")
        if prof.get("open_issue") or (isinstance(mood, dict) and mood.get("word") == "불만"):
            continue
        settles, paid = _paid_history(prof)
        is_regular = settles > 0
        comp_unhappy = (feel_good is False and bool(feel_about) and feel_about != SHOP_NAME)

        best = None
        for label, phrase in _requests(thinking):
            item = _match_catalog(label, phrase, stocked, prof, paid)
            if item is None:
                unmet[label] += 1
                continue
            sku = item.get("sku")
            sku_bonus = max(0, len(PRIORITY_SKUS) - _sku_rank(sku))
            score = (30 if comp_unhappy else 0) + (20 if is_regular else 0) + 10 + sku_bonus
            score += (10 if settles >= 2 else 0) + (5 if sku in paid else 0)
            reasons = []
            if comp_unhappy:
                reasons.append(f"타점불만({feel_about}:{feeling})")
            if is_regular:
                reasons.append("우리단골")
            reasons.append(f"{label} 수요")
            exp = item.get("expires_at")
            hours_left = round((float(exp) - now) / 3600, 1) if isinstance(exp, (int, float)) and exp > now else None
            cand = {
                "name": name,
                "short_name": short_name,
                "ambiguous_name": names[short_name] != 1,
                "lives_in": h.get("lives_in"),
                "item_label": label,
                "sku": sku,
                "product": str(item.get("name") or "")[:40],
                "grade": item.get("grade"),
                "price": item.get("price"),
                "checkout_total": _checkout_total(item["price"]),
                "available": item["available"],
                "hours_left": hours_left,
                "score": score,
                "competitor_unhappy": comp_unhappy,
                "regular": is_regular,
                "settles": settles,
                "verified": is_regular and "settles" in prof,
                "prior_sku": sku in paid,
                "why": " + ".join(reasons),
                "thinking": thinking[:70],
            }
            if len(item["name"]) > 40:
                cand["offer_label"] = short_label(item["name"])
            if best is None or cand["score"] > best["score"]:
                best = cand
        if best is not None:
            targets.append(best)

    targets.sort(key=lambda x: (-x["score"], _sku_rank(x["sku"]), x["name"]))
    market_day = bool(village.get("market_day")) if isinstance(village, dict) else False
    payday = bool(village.get("payday")) if isinstance(village, dict) else False
    # Use all requests before truncation. The village-wide name flag survives replay.
    ad = build_forum_ad_155(stocked, targets, now, market_day=market_day, payday=payday)

    return {
        "at": time.strftime("%F %H:%M", time.localtime(now)),
        "ts": int(now),
        "weekday": (village or {}).get("weekday"),
        "part": (village or {}).get("part"),
        "weather": (village or {}).get("weather"),
        "market_day": market_day,
        "payday": payday,
        "in_town_count": len(in_town),
        "matched_count": len(targets),
        "targets": targets[:12],
        "unmet_in_town": unmet.most_common(8),
        "forum_ad_155": ad,
        "forum_ad_len": len(ad),
    }


def _load(path):
    try:
        data = json.loads((R / path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def write(now=None, fetch=None):
    now = now or time.time()
    village = (fetch or get)("/api/village")
    catalog = _load("public/catalog.json") or {}
    shelf = _load("ops/shelf_units.json") or {}
    items = _verified_items(catalog.get("items"), shelf.get("units"), _load("holds.json"), now)
    out = compute(now, village, items, _load("buyer_profiles.json"))
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)
    return out


if __name__ == "__main__":
    print(json.dumps(write(), ensure_ascii=False, indent=1))
