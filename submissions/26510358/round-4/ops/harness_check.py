#!/usr/bin/env python3
"""Harness checks the model cannot skip: measured by code every 5 minutes (ops/owner_desk.py tick) and written to
harness_check.json, which the agent reads at REVIEW (recall) and the owner's app shows.

Why (11-27): the agent's own "tool fails" count stayed 0 while a2a_handler called eggs we held missing, sent
checkouts for units sold minutes before, and grew into a 34-version exec chain. These checks look at what customers
got, not at whether code raised.

  replies      last 2 h of customers.jsonl: inquiries, replies with no checkout, empty "상품명을 알려" replies,
               checkouts naming a unit the ledger shows sold or expired before the reply
  tools        exec/.deprecated chains, kit.pay outside pay_guard, forges per tool in 24 h
  memory       notes.md size (the prompt shows only its last 3,000 characters)
  restock      what customers asked for and we lacked (wanted.jsonl, 24 h) against the market: settles and median
               price (12 h ledger), wholesale unit cost paid by shops, our net margin after fees, our expiries
"""
import math
import json
import re
import statistics
import sys
import tempfile
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DRY = "--dry" in sys.argv     # 12-04: dry run writes no side files (price_uplift.json)
MARKET = "https://market.ourolabs.ai"
SHOP_URL = "https://shop.hermes-market.shop"
SHOP_NAME = "Hermes Shop"
KST = timezone(timedelta(hours=9))


def lines(p):
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=15) as r:
        return json.loads(r.read())


def ledger_since(seconds, now, fetch=None):
    """Read through the time boundary at a fixed market head, even on a busy day."""
    fetch = fetch or get
    head = fetch("/api/ledger?after=-1")
    if not head:
        return []
    end = head[-1]["seq"]
    chunks = []
    cutoff = now - seconds
    while end > 0:
        start = max(0, end - 500)
        cursor = start
        chunk = []
        while cursor < end:
            page = fetch(f"/api/ledger?after={cursor}")
            rows = [event for event in page if event["seq"] <= end]
            if not rows or any(event["seq"] != cursor + n for n, event in enumerate(rows, 1)):
                raise ValueError(f"공개 원장 구간 누락 (seq {cursor + 1})")
            chunk.extend(rows)
            cursor = rows[-1]["seq"]
        chunks.append([event for event in chunk if event["ts"] >= cutoff])
        if chunk[0]["ts"] < cutoff:
            break
        end = start
    return [event for chunk in reversed(chunks) for event in chunk]


def jwt_body(tok):
    import base64
    try:
        b = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except (IndexError, ValueError, AttributeError):
        return {}


def registered_shop():
    """Public registration supplies inventory counts and the checkout verification address."""
    try:
        return next(x for x in get("/api/shops")["shops"] if x.get("name") == SHOP_NAME)
    except (StopIteration, KeyError, OSError, ValueError):
        return {}


def stocked_names(catalog, shop=None):
    me = registered_shop() if shop is None else shop
    names = {x["sku"]: x.get("name", "") for x in catalog}
    return [names.get(s, "") for s, n in (me.get("stock") or {}).items() if n]


MISSING = re.compile(r"([가-힣A-Za-z0-9]{1,12})(?:\s*[ABC]등급)?(?:은\(는\)|은|는)?\s*없습니다")


EMPTY = ("원하시는 상품명", "요청을 정확히 확인하지 못했습니다")


def reply_of(r):
    """(reply text, checkouts) from a customers.jsonl row; a2a_handler changed its log format at v40
    (reply as a string plus response_data) from v11-v34 (reply as {reply, data})."""
    rep = r.get("reply")
    if isinstance(rep, dict):
        data = rep.get("data") if isinstance(rep.get("data"), dict) else {}
        return str(rep.get("reply") or ""), data.get("checkouts") or []
    data = r.get("response_data") if isinstance(r.get("response_data"), dict) else {}
    return str(rep or r.get("you") or ""), data.get("checkouts") or []


def clock_skew():
    """Seconds our clock runs ahead of the market's (11-29: +155 s, this machine's NTP is not synchronized).
    Checkout iat and customers.jsonl times are ours, ledger times are the market's, so compare after subtracting this."""
    try:
        req = urllib.request.Request(MARKET + "/api/board", method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as r:
            import email.utils
            return time.time() - email.utils.parsedate_to_datetime(r.headers["date"]).timestamp()
    except Exception:
        return 0.0


def handler_forged_at():
    try:
        return float(json.loads((R / "tools/a2a_handler/forge.json").read_text(encoding="utf-8")).get("forged_at") or 0)
    except (OSError, ValueError):
        return 0.0


def tokens_today(now):
    """Tokens the shim logged since local midnight, and the owner's daily cap (11-29: the agent burned 44M by 10:30
    because WORK MODE kept it awake every 1-2 min all night on a problem the last forge had already addressed)."""
    day, used = time.strftime("%F", time.localtime(now)), 0
    for r in lines(R / "logs/llm-shim.jsonl"):
        if time.strftime("%F", time.localtime(float(r.get("ts") or 0))) == day:
            used += (r.get("usage") or {}).get("total_tokens") or 0
    try:
        cap = int(json.loads((R / "owner_limits.json").read_text(encoding="utf-8")).get("daily_tokens") or 0)
    except (OSError, ValueError):
        cap = 0
    return {"used": used, "cap": cap, "pct": round(100 * used / cap) if cap else None}


def replies(now, ledger, held=(), skew=None):
    """Only replies written after a2a_handler's latest forge count as problems (older ones were made by code that no
    longer runs; they show up as before_forge so the agent can judge its fix, without holding it in WORK MODE)."""
    since = max(now - 7200, handler_forged_at())
    old = sum(1 for r in lines(R / "customers.jsonl") if now - 7200 < (r.get("at") or r.get("ts") or 0) <= since)
    gone = {}
    skew = clock_skew() if skew is None else skew
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and d.get("unit"):
            gone[d["unit"]] = (e["ts"], d.get("buyer"))
        if e.get("kind") == "expire" and d.get("shop") == SHOP_NAME:
            for u in d.get("units") or []:
                gone[u] = (e["ts"], None)
    c, stale = Counter(), []
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        if t <= since:
            continue
        text, cos = reply_of(r)
        c["inquiries"] += 1
        c["no_checkout"] += not cos
        c["empty_reply"] += any(x in text for x in EMPTY)
        c["said_on_hold"] += "판매가를 확인 중" in text   # v45 dropped "보류 중이거나" (11-30)
        c["posted_price_refused"] += "최저 판매가는" in text
        q = str(r.get("text") or "")
        floor = re.search(r"([AB])\s?등급\s?이상", q)
        for co in cos:
            g = str((co or {}).get("grade") or jwt_body((co or {}).get("checkout_jwt", "")).get("grade") or "")
            if floor and g and g > floor.group(1):
                c["below_asked_grade"] += 1
                stale.append({"at": time.strftime("%H:%M", time.localtime(t)), "asked": floor.group(0), "sent": g})
            for ex in re.findall(r"([ABC])\s?등급\s?(?:은|는)?\s?(?:제외|말고|빼고|안\s?사)", q):
                if g == ex:
                    c["excluded_grade_sent"] += 1
        refused = re.findall(r"([가-힣]{2,4})(?:랑|와|과|은|는)?\s?[^.?!]{0,12}(?:안 살|사지 않|찾는 게 아니|필요 없)", q)
        if refused and any(any(w in str((co or {}).get("name") or "") for w in refused) for co in cos):
            c["refused_item_sent"] += 1
        for m in MISSING.finditer(text):
            k = m.group(1)
            if len(k) >= 2 and any(k in n for n in held):
                c["said_missing_but_stocked"] += 1
                stale.append({"at": time.strftime("%H:%M", time.localtime(t)), "said_missing": k})
        for co in cos:
            body = jwt_body(co.get("checkout_jwt", "")) if isinstance(co, dict) else {}
            u = body.get("unit")
            if not (isinstance(co, dict) and co.get("checkout_jwt")):
                c["unsigned_checkout"] += 1
            elif "claim" not in body:          # week-14: the customer's receipt shows "the shop had said grade X" only from the JWT claim
                c["no_claim"] += 1
            elif body.get("claim") not in ("A", "B", "C") or (co.get("grade") in ("A", "B", "C") and body["claim"] != co["grade"]):
                c["bad_claim"] += 1
            if u in gone and gone[u][0] < t - skew - 5 and gone[u][1] != r.get("claimed_from"):
                stale.append({"at": time.strftime("%H:%M", time.localtime(t)), "unit": u})
    c["checkout_for_gone_unit"] = sum(1 for x in stale if "unit" in x)
    return {**c, **dup_checkouts(now, since), "examples": stale[-3:], "before_forge": old, "clock_skew_s": round(skew),
            "handler_forged": time.strftime("%H:%M", time.localtime(since)) if since > now - 7200 else None}


QTY = re.compile(r"(?:[2-9]|두|세|네|다섯)\s?(?:개|팩|봉|병|통|묶음|세트)|개씩|여러\s?개")
SIG_COMPLAINT = re.compile(r"서명[^.?!]{0,20}(?:확인[이가]? ?안|확인되지|맞지 않|아니)")


def dup_checkouts(now, since):
    """12-01 17:39-17:56: a one-unit ask for 크리넥스 got two checkouts (two units of the same SKU, the reply line
    printed twice); three buyers refused with "결제서 두 개 중 하나는 가게 지갑 서명이 아니다" and left, and no
    reply with two same-SKU checkouts settled all day (every signature checked out valid: the buyer matches ONE
    agreed checkout, the second reads as a forgery). Counts same-SKU duplicates when the ask names no quantity."""
    out = {"dup_checkout": 0, "dup_checkout_24h": 0, "sig_complaint": 0, "dup_examples": []}
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        if t <= now - 86400:
            continue
        q = str(r.get("text") or "")
        out["sig_complaint"] += t > since and bool(SIG_COMPLAINT.search(q))
        _, cos = reply_of(r)
        skus = Counter(str((co or {}).get("sku") or jwt_body((co or {}).get("checkout_jwt", "")).get("item") or "")
                       for co in cos if isinstance(co, dict))
        if any(n > 1 for k, n in skus.items() if k) and not QTY.search(q):
            out["dup_checkout_24h"] += 1
            out["dup_checkout"] += t > since
            out["dup_examples"] = (out["dup_examples"] + [f"{time.strftime('%H:%M', time.localtime(t))} "
                                   f"{r.get('claimed_from') or ''} '{q[:30]}' → 같은 상품 결제서 {max(skus.values())}장"])[-3:]
    return out


def reissue_prices(now, since):
    """Compare one buyer's quotes for the same SKU and grade. An honest stockout needs no substitute."""
    out = {"reprice_up": 0, "reprice_up_24h": 0, "reprice_examples": []}
    first = {}
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        if t <= now - 86400 - 3600:
            continue
        _, cos = reply_of(r)
        hm = time.strftime("%H:%M", time.localtime(t))
        for co in cos:
            if not isinstance(co, dict):
                continue
            b = jwt_body(co.get("checkout_jwt", ""))
            sku, price = co.get("sku") or b.get("item"), co.get("price") or b.get("price")
            grade = co.get("grade") or co.get("claim") or b.get("claim")
            if not r.get("claimed_from") or not sku or grade not in ("A", "B", "C") or type(price) is not int or price <= 0:
                continue
            k = (r["claimed_from"], sku, grade)
            if k in first and t - first[k][0] < 3600 and price > first[k][1] and t > now - 86400:
                out["reprice_up_24h"] += 1
                out["reprice_up"] += t > since
                out["reprice_examples"] = (out["reprice_examples"] + [f"{hm} {sku} {grade} {first[k][1]}→{price}"])[-3:]
            if k not in first or t - first[k][0] >= 3600:
                first[k] = (t, price)
    return out


def warranty_gap(now, ledger):
    """12-01 18:38 백승룡: "보증 조건이 있는 상품만 검토" got 크리넥스 with 0 h and left (he had bought it from us
    11-30 and it broke 2.04 h after the sale, no warranty). Market goods (no expiry) in 24 h: 33 of 49 settles carried a
    warranty (23 of them 72 h); 6 broke, all 2-5 h after the sale. Counts asks for a warranty that got 0 h, our goods
    on the shelf at 0 h, and the market's warranty share."""
    asks, lost = 0, []
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        q = str(r.get("text") or "")
        if t <= now - 86400 or "보증" not in q or not re.search(r"보증[^.?!]{0,15}(?:있는|조건|필요|만|원)", q):
            continue
        _, cos = reply_of(r)
        if not any(((co or {}).get("warranty_hours") or 0) > 0 for co in cos if isinstance(co, dict)):
            asks += 1
            lost.append(f"{time.strftime('%H:%M', time.localtime(t))} {r.get('claimed_from') or ''} '{q[:28]}'")
    goods = [e["data"] for e in ledger if e.get("kind") == "settle" and now - e.get("ts", 0) <= 86400
             and "expires_at" in (e.get("data") or {}) and e["data"]["expires_at"] is None]   # settles without the key are not goods
    with_w = sum(1 for d in goods if (d.get("warranty_hours") or 0) > 0)
    try:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        items = []
    zero = [str(i.get("name"))[:14] for i in items if not i.get("expires_at") and not (i.get("warranty_hours") or 0)]
    return {"asked_got_zero": asks, "examples": lost[-3:], "market_goods": len(goods), "market_with_warranty": with_w,
            "our_goods_zero": zero}


def tools(now):
    out = {"chains": [], "pay_outside_guard": [], "forges_24h": {}}
    for d in sorted((R / "tools").glob("*/logic.py")):
        src = d.read_text(encoding="utf-8", errors="replace")
        name = d.parent.name
        if re.search(r"\bexec\(|\.deprecated", src):
            out["chains"].append(name)
        if name not in ("pay_guard", "warranty_refund") and re.search(r"kit\.pay\(", src):   # 12-01 20:55 owner: refunds pay too
            out["pay_outside_guard"].append(name)
    n = Counter(r.get("tool") for r in lines(R / "logs" / "forge.jsonl") if now - (r.get("ts") or 0) <= 86400)
    out["forges_24h"] = dict(n.most_common(6))
    return out


from pack_demand import KEYS, MISS_WORDS


HERO_N, HERO_HOLD = 5, 4     # 11-30 owner: copy the leaders' never-out-of-stock top 5
FRESH = ("계란", "두부", "취나물", "시금치", "김치", "우유", "콩나물", "돼지고기", "삼겹살", "고등어", "과일", "빵")


NONE_SAID = ("없습니다", "재고 없음", "재고가 없", "조건에 맞는 재고", "준비되지", "없어요")
STAPLE_N = 10     # 12-04 10:30: 6 -> 10, leaders hold 13 of the top 15


def shim_off(now):
    """12-01 13:09: with LLM=market the kit calls the market's model desk directly, so the shim's edit-forge expansion
    and stub guard are gone; an edit-style forge of a2a_handler (36,000 chars) became a 2-line 'defer' stub. True when
    the shim has logged no model call for 20 minutes."""
    try:        # the systemd unit says which model the kit uses (ops/run_server.sh bakes LLM= into it)
        return 'Environment="LLM=market"' in (Path.home() / ".config/systemd/user/shop-kit.service").read_text(encoding="utf-8")
    except OSError:
        return False


def sold_recent(now, ledger, hours=48):
    """12-01 14:40 owner (stop the bleeding): SKUs WE sold in the last 48 h. Only these are restocked; new-item trial
    buys stopped after 그릭요거트 4 units (24,390) bought 13:03-13:25 sat unsold while the rank fell 21 -> 30.
    The 24 h ledger is extended with ops/our_sales.json (sku -> last sale ts)."""
    p = R / "ops" / "our_sales.json"
    try:
        seen = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and d.get("sku"):
            seen[d["sku"]] = max(float(seen.get(d["sku"], 0)), e["ts"])
    try:
        p.write_text(json.dumps(seen), encoding="utf-8")
    except OSError:
        pass
    return {k for k, t in seen.items() if now - float(t) <= hours * 3600}


LEAD_ALIASES = {"달걀": "계란", "둥굴레": "둥굴레차", "휴지": "크리넥스", "티슈": "크리넥스"}
LEAD_GRADE = re.compile(r"([ABC])\s*(?:등급|급)", re.I)
SELLER_QUESTION = r"(?:(?:파는|살\s*수\s*있는|구할\s*수\s*있는)\s*곳\s*있(?:나요|을까요)|어디(?:서)?\s*파나요)"
CURRENT_REQUEST = re.compile(
    r"(?:지금|아직|오늘)?\s*(.+?)[은는을를이가만]?\s*(?:아직|지금|계속)?\s*"
    r"(?:(?:찾|구하)고\s*있(?:어요|습니다|는데요)|찾아요|찾습니다|구합니다|필요(?:해요|합니다)|"
    r"사고\s*싶(?:어요|습니다)|못\s*샀(?:어요|습니다)|" + SELLER_QUESTION + r")")


def _forum_request(text, cached):
    """Require a self-contained request. A rule cache labels whole posts, never individual products."""
    import village_radar as vr
    from pack_demand import CLAUSE_END, SIZE
    src = cached.get("src") if isinstance(cached, dict) else None
    if cached is not None and src not in ("rule", "llm"):
        return
    parts = [" ".join(s.split()) for s in CLAUSE_END.split(vr._normalize_pack(text)) if s.strip()]
    if not parts:
        return
    request = CURRENT_REQUEST.fullmatch(parts[0])
    if request:
        if len(parts) > 2 or (len(parts) == 2 and not re.fullmatch(SELLER_QUESTION, parts[1])):
            return
        scope = request[1].strip()
    elif src == "llm" and (miss := re.fullmatch(r"(.+?)[은는이가]?\s*품절(?:이래요|입니다|이에요)", parts[-1])):
        # A scoped LLM stockout can remain background, even after another item was bought.
        scope = miss[1].strip()
    elif not src and len(parts) == 1 and (concern := re.fullmatch(
            r"(.+?)\s*(?:샀는데|찾았는데).*(?:헷갈|찜찜)(?:리네요|했어요|하네요)", parts[0])):
        # Keep unresolved feedback as context only. Buying or finding is never an invitation.
        scope = concern[1].strip()
    else:
        return
    grades = LEAD_GRADE.findall(scope)
    # Compare the entire remaining name, including variety. Unparsed conditions, prices,
    # extra nouns and other instructions must not collapse to a category keyword.
    name = "".join(SIZE.sub("", vr.PACK.sub("", LEAD_GRADE.sub("", scope))).split())
    name = LEAD_ALIASES.get(name, name)
    if len(grades) > 1 or not any(w in name for w in (*MISS_WORDS, *vr.CATALOG_WORDS)):
        return
    if src == "llm":
        outcomes = {r.get("outcome") for r in cached.get("items") or [] if isinstance(r, dict)
                    and (word := r.get("item")) and LEAD_ALIASES.get(word, word) in name}
        if not outcomes or not outcomes <= {"looking", "out_of_stock"}:
            return
    return name, scope, grades[0].upper() if grades else None, bool(request)


def _forum_match(items, now, name, scope, grade, llm):
    import village_radar as vr
    from pack_demand import word_matches
    grades = ("A", "B", "C") if llm or grade else ("A", "B")
    matches = []
    for item in items:
        if not isinstance(item, dict) or item.get("grade") not in grades or (grade and item["grade"] != grade):
            continue
        title, units, price = item.get("name"), item.get("units"), item.get("price")
        if not isinstance(title, str) or type(price) is not int or not isinstance(units, list):
            continue
        stock = item.get("stock", len(units))
        if type(stock) is not int or stock <= 0 or not any(isinstance(u, str) and u.strip() for u in units):
            continue
        if not word_matches(name, "".join(title.split())) or ACCESSORY.search(title):
            continue
        if name in vr.CATALOG_WORDS and not vr._matches(name, item):
            continue
        if not vr._pack_matches(scope, title):
            continue
        valid = price > 0 and ("expires_at" not in item or vr._valid_expiry(item["expires_at"], now, item["grade"]))
        if valid or llm:
            matches.append((not valid, "BAC".index(item["grade"]), price, item))
    if matches:
        invalid, _, price, item = min(matches, key=lambda row: row[:3])
        offer = (f"{SHOP_NAME} {item['name']} {item['grade']}등급 1개 {price:,}원, "
                 f"수수료 포함 총액 {price + price // 100 + 210:,}원")
        if invalid or len(offer) > 155:
            return "게시 보류. 상품 규격·가격·잔여 기한 확인 필요"
        return offer


def forum_leads(now, items, window=1800, *, host_now=None):
    """Read recent requests on the market clock. Check local post history on the host clock."""
    from forum_history import local_history, post_id
    host_now = now if host_now is None else host_now
    history = local_history(R, host_now)

    def posts(path):
        try:
            data = get(path)
        except (OSError, ValueError):
            return []
        if isinstance(data, dict):
            return next((v for v in data.values() if isinstance(v, list)), [])
        return data if isinstance(data, list) else []

    buyers = posts("/api/forum?role=buyer&limit=80")
    recent = posts("/api/forum?limit=100")
    merged, reply_counts, children, answered = {}, Counter(), defaultdict(set), set()
    for p in recent + buyers:
        if not isinstance(p, dict) or not (pid := post_id(p.get("id"))):
            continue
        ts = p.get("ts")
        if type(ts) not in (int, float) or not 0 <= now-ts < 3600:
            continue
        parent = post_id(p.get("thread"))
        if p.get("author") == SHOP_NAME:
            history.record(host_now - (now-ts), parent)
        if parent:
            children[parent].add(pid)
        if p.get("role") != "buyer" or p.get("thread") is not None or now-ts > window:
            continue
        nested = p.get("replies") if isinstance(p.get("replies"), list) else []
        if any(isinstance(reply, dict) and reply.get("author") == SHOP_NAME for reply in nested):
            answered.add(pid)
        reply_counts[pid] = max(reply_counts[pid], post_id(p.get("reply_count")) or 0, len(nested))
        merged[pid] = p
    if not merged or not history.can_reply(host_now):
        return []
    from demand_signal import read_cache
    intents = read_cache()
    answered.update(history.replies)
    out = []
    for pid, p in merged.items():
        if pid in answered:
            continue
        t = str(p.get("text") or "")
        if SHOP_NAME in t:
            continue                     # a post about us is answered by talking to that buyer, not by a pitch
        cached = intents.get(pid, intents.get(str(pid)))
        request = _forum_request(t, cached)
        if not request:
            continue
        name, scope, grade, current = request
        offer = _forum_match(items, now, name, scope, grade, (cached or {}).get("src") == "llm")
        if not offer:
            continue
        rc = max(reply_counts[pid], len(children[pid]))
        out.append({"thread": pid, "item": name, "replies": rc, "ts": float(p.get("ts") or 0),
                    "offer": offer, "current_request": current})
    out.sort(key=lambda r: (r["replies"] > 0, -r["ts"]))
    return [{k: v for k, v in r.items() if k != "ts"} for r in out[:6]]


def short(name):
    import re as _re
    n = _re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", str(name))
    return " ".join(n.split()[:3])


def staples(now, ledger):
    """12-01 owner (top-3 benchmark): the market's best sellers of the last 24 h by SKU (food and daily goods, any shop).
    SUNGJINHO/아마-ZONE never run out of these; we held 3 eggs and no kimchi or mackerel. -> [(sku, name, settles_24h)]"""
    c, nm = Counter(), {}
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("sku") and now - e["ts"] <= 86400 and isinstance(d.get("amount"), int) \
                and d["amount"] < 50_000:
            c[d["sku"]] += 1
            nm.setdefault(d["sku"], str(d.get("name") or ""))
    return [(k, nm.get(k, ""), n) for k, n in c.most_common(STAPLE_N)]


ACCESSORY = re.compile(r"꽂이|거치대|걸이|홀더|케이스|정리대|보관함")


def buyer_requests(now):
    """Retain each buyer's product-specific pack terms until matching them to a SKU."""
    from pack_demand import item_phrases, pack_fits, specifies_pack
    direct, missed = defaultdict(dict), defaultdict(dict)
    for r in lines(R / "logs" / "talk.jsonl"):
        buyer = r.get("from")
        if not buyer or not 0 <= now - float(r.get("ts") or 0) <= 86400:
            continue
        text = str(r.get("text") or "").replace("달걀", "계란")
        reply = str(r.get("reply") or "")
        for word, phrase in item_phrases(text, MISS_WORDS).items():
            if re.search(re.escape(word) + r"\s*(?:은|는|이|가|을|를|도)?\s*(?:이미\s*(?:샀|구매했)|필요\s*없|안\s*(?:살게|삽니다))", phrase):
                direct[word].pop(buyer, None)
                missed[word].pop(buyer, None)
                continue
            prior = direct[word].get(buyer)
            if prior and specifies_pack(prior) and not specifies_pack(phrase) and not re.search(
                    r"(?:규격|포장|크기).{0,6}(?:상관\s*없|관계\s*없)|아무\s*(?:규격|포장)", phrase):
                phrase = prior
            direct[word][buyer] = phrase
            item_lines = [line for line in reply.replace("달걀", "계란").splitlines() if word in line]
            price_pattern = r"\d\s*(?:credits?\b|원|크레딧)"
            offers = [line.split(" / ")[0] for line in item_lines
                      if re.search(price_pattern, line, re.I) and not any(m in line for m in NONE_SAID)]
            availability = " ".join(item_lines) if item_lines else ("" if re.search(price_pattern, reply, re.I) else reply)
            if any(pack_fits(phrase, name) for name in offers):
                missed[word].pop(buyer, None)
            elif offers or buyer in missed[word] or any(marker in availability for marker in NONE_SAID):
                missed[word][buyer] = phrase
    return direct, missed


def restock_candidate(word, requests, names, market_sales, *, stock=None, costly=(), preferences=None, eligible=None):
    """Compare named variants and pack requirements before choosing one SKU for a buyer group."""
    from pack_demand import REJECT, pack_fits, word_matches
    products = {sku: names[sku] for sku in market_sales if word_matches(word, names.get(sku, ""))
                and not (ACCESSORY.search(names[sku]) and not ACCESSORY.search(word))}
    # A named variety/brand printed on competing SKUs is evidence about which product the buyer wants.
    labels = {t for name in products.values() for t in re.findall(r"[가-힣A-Za-z]{2,}", name.lower())
              if t != word and t not in ("kg", "ml", "상등급", "상품", "포장", "묶음", "단품", "소포장", "대용량", "등급")}
    terms = {buyer: [(t, not REJECT.match(phrase.lower().partition(t)[2])) for t in labels if t in phrase.lower()]
             for buyer, phrase in requests.items()}
    candidates = []
    for sku, name in products.items():
        buyers = [b for b, p in requests.items() if pack_fits(p, name) and all((t in name.lower()) == want for t, want in terms[b])]
        if buyers and (eligible is None or eligible(sku, buyers)):
            defer, received = (preferences or {}).get(sku, (int(sku in costly), False))
            candidates.append((len(buyers), bool((stock or {}).get(sku)), -defer, received, market_sales[sku], sku, buyers))
    if not candidates:
        return [], 0, None
    *_, sales, sku, buyers = max(candidates)
    return buyers, sales, sku


def high_ticket(now, ledger, catalog):
    """11-30 21:00 owner: Kiro Select (5th) and yms979 (6th) sell appliances: few sales, large profit each. Before we
    try one, the harness weighs it from the ledger: SKUs whose median supply cost >= 30,000, how often other shops
    restock them in 24 h (they sell), and our own price evidence (settles with a visible amount, 5+). No visible price
    -> hold: we cannot know the margin, and pay_guard rejects units over 50,000 (unverified_or_high_ticket_units)."""
    names = {x.get("sku"): x.get("name", "") for x in catalog or []}
    cost, amt, exp, shops = defaultdict(list), defaultdict(list), Counter(), defaultdict(set)
    for e in ledger:
        if now - e.get("ts", 0) > 86400:
            continue
        d = e.get("data") or {}
        if e.get("kind") == "supply" and d.get("qty") and isinstance(d.get("total"), (int, float)):
            cost[d.get("sku")].append(d["total"] / d["qty"])
            shops[d.get("sku")].add(d.get("shop"))
        elif e.get("kind") == "settle" and d.get("sku") and isinstance(d.get("amount"), int) and d["amount"] > 0:
            amt[d["sku"]].append(d["amount"])
        elif e.get("kind") == "expire":
            exp.update(d.get("skus") or [])
    out = []
    for k, v in cost.items():
        c = statistics.median(v)
        if c < 30000:
            continue
        p = statistics.median(amt[k]) if len(amt[k]) >= 5 else None
        unit = int(p - p // 100 - 210 - c) if p else None
        if p is None:
            verdict = "공개 정산 가격 5건 미만, 매입 보류"
        elif exp[k]:
            verdict = "만료 이력: 매입 보류"
        elif unit < max(5000, 0.08 * c):
            verdict = f"개당 이익 {unit:,}: 묶이는 돈 대비 얇음, 매입 보류"
        else:
            verdict = f"시장 가격 차이 {unit:,} 추정, 실주문 이익 미검증으로 매입 보류"
        out.append({"sku": k, "name": str(names.get(k, ""))[:20], "unit_cost": int(c), "restocks_24h": len(v),
                    "shops": len(shops[k]), "price_samples": len(amt[k]), "median_price": int(p) if p else None,
                    "unit_profit": unit, "verdict": verdict})
    out.sort(key=lambda r: -r["restocks_24h"])
    return out[:8]


AD_WORDS = ("계란", "둥굴레차", "총각김치", "취나물", "시금치", "두부", "고등어", "가자미", "김치", "커피", "쌀", "부추", "칼국수")


def forum_ad_gaps(now, ledger, posts=None, items=None, *, host_now=None, market_catalog=()):
    """Only suggest independently eligible merchandise missing from recent original ads."""
    import benchmark
    from scenario_check import headline_candidates
    posts = benchmark.forum_rows(now, get) if posts is None else posts
    ours = [p for p in posts if isinstance(p, dict) and p.get("author") == SHOP_NAME
            and p.get("role") == "shop" and p.get("thread") is None and 0 <= now - (p.get("ts") or 0) < 3600]
    if len(ours) < 2:
        return None
    text = " ".join(str(p.get("text") or "") for p in ours)
    if items is None:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    top = [sku for sku, _, n in staples(now, ledger) if n >= 100]
    prices = defaultdict(list)
    for row in ledger:
        d = row.get("data") or {}
        if (row.get("kind") == "settle" and now-43200 <= row.get("ts", 0) <= now
                and type(d.get("amount")) is int and d["amount"] > 0 and d.get("sku") in top):
            prices[d["sku"], d.get("grade")].append(d["amount"])
    hours = {x["sku"]: x["shelf_hours"] for x in market_catalog or ()
             if isinstance(x, dict) and x.get("sku") and x.get("shelf_hours")}
    held, seen = [], set()
    for it in sorted(items, key=lambda x: (top.index(x["sku"]) if x.get("sku") in top else 99, x.get("grade", "Z"))):
        w = next((w for w in AD_WORDS if w in str(it.get("name") or "")), None)
        samples = prices[it.get("sku"), it.get("grade")]
        if not samples or not w or w in seen or type(it.get("price")) is not int or not 0 < it["price"] <= statistics.median(samples):
            continue
        ctx = dict(catalog=[it], now=host_now or now, market_now=now, shelf_hours=hours)
        if any(headline_candidates(ctx)):
            seen.add(w)
            held.append((w, it.get("grade"), it.get("price")))
    missing = [h for h in held if h[0] not in text]
    if not missing:
        return None
    return (f"최근 1시간 광고 {len(ours)}개에 없는 인기 상품 후보 "
            + ", ".join(f"{w} {g} {p}" for w, g, p in missing[:3])
            + ". 게시 전 최신 진열·실재고·보류를 대조하고 규격·등급·판매가·한 개 결제 총액·수량이 불명확하면 제외")


def price_changes(targets):
    """Only ask for changes the applicator can make at this tick."""
    return [t for t in targets if t.get("target") and not t.get("deferred")
            and t["price"] != t["target"] and t["target"] >= t["floor"]]


def incoming_skus(restock):
    return {r.get("sku") or r.get("item") for r in restock
            if (r.get("target_held") or 0) > (r.get("held_now") or 0)}


def price_inventory(items, stock, restock, *, now=None, market_catalog=()):
    """Do not force a price when incoming or unlisted units could be in the tool's batch."""
    items = [x for x in items if isinstance(x, dict) and isinstance(x.get("sku"), str) and x["sku"]]
    held = Counter()
    hours = {p["sku"]: p["shelf_hours"] for p in market_catalog or ()
             if isinstance(p, dict) and p.get("sku") and type(p.get("shelf_hours")) in (int, float)
             and p["shelf_hours"] > 0}
    shelf = {}
    if hours and now is not None:
        try:
            shelf = json.loads((R / "ops/shelf_units.json").read_text(encoding="utf-8")).get("units") or {}
        except (OSError, ValueError):
            pass
    seen, changed = {}, set()
    for x in items:
        sku = x["sku"]
        for uid in x.get("units") or []:
            if not isinstance(uid, str) or not uid:
                changed.add(sku)
                continue
            if uid in seen:
                changed.update((sku, seen[uid]))
            seen[uid] = sku
            held[sku] += 1
            if sku not in hours or now is None:
                continue
            unit = shelf.get(uid) or {}
            expiry = unit.get("expires_at")
            if unit.get("sku") != sku or type(expiry) not in (int, float) or not expiry > now:
                changed.add(sku)
                continue
            share = (expiry - now) / (hours[sku] * 3600)
            if x.get("grade") != ("A" if share >= .8 else "B" if share >= .45 else "C"):
                # Both source and destination batches have changed cost composition.
                changed.add(sku)
    incoming = incoming_skus(restock)
    return [x for x in items if x["sku"] not in incoming | changed and held[x["sku"]] == stock.get(x["sku"])]


def price_correction(targets):
    """Use exact SKU/grade keys. A name prefix can match several packs."""
    changes = price_changes(targets)
    lines = [f"{t['sku']} {t['grade']} {t['price']}→{t['target']}" for t in changes]
    # An ordinary refresh of another SKU can otherwise reset a below-median price.
    keep = [f"{t['sku']} {t['grade']} {t['price']}→{t['price']}" for t in targets
            if t.get("target") and t["floor"] <= t["price"] < (t.get("median") or 0)
            and (t["price"] == t["target"] or abs(t["price"] - t["target"]) * 100 < 2 * t["price"])]
    if not lines:
        return "인기 상시품 게시가 유지: " + ", ".join(keep) if keep else None
    label = "2% 넘게" if all(abs(t["price"] - t["target"]) * 100 > 2 * t["price"] for t in changes) else "2% 이상"
    message = f"목표가와 {label} 다른 상품 {len(lines)}개: " + ", ".join(lines)
    if keep:
        message += ". 게시가 유지: " + ", ".join(keep)
    if any(t.get("excluded") and t.get("endgame") for t in targets):
        return message + ". stock_and_price mode=dynamic, max_loss_per_day=0. 활성 예약·견적과 원가 하한을 검토한 뒤 판단"
    return message + ". stock_and_price {mode:dynamic} 실행"


def hero_prices(now, ledger, catalog_items, targets=None):
    """Audit the same buffered grade targets that go to stock_and_price."""
    try:
        top = (json.loads((R / "benchmark.json").read_text(encoding="utf-8")).get("top15") or [])[:HERO_N]
    except (OSError, ValueError):
        return []
    if targets is None:
        targets = _planned_prices(now, ledger, catalog_items)
    heroes = {x.get("sku") for x in top}
    return [f"{t['name'][:10]} {t['grade']} {t['price']}→{t['target']}" for t in price_changes(targets)
            if t["sku"] in heroes and t["price"] > t["target"]]


def order_seqs(orders):
    """{order: {settle, broken}} ledger seqs, cached in ops/order_seqs.json (scans back from head once per order)."""
    cp = R / "ops" / "order_seqs.json"
    try:
        cache = json.loads(cp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    for o in orders:
        if o in cache and cache[o].get("settle") and cache[o].get("broken"):
            continue
        found = {}
        try:
            head = get("/api/ledger?after=-1&limit=1")
            head = (head if isinstance(head, list) else head.get("entries", []))[-1]["seq"]
            after = max(0, head - 60000)
            while after < head and not (found.get("settle") and found.get("broken")):
                page = get(f"/api/ledger?after={after}&limit=500")
                page = page if isinstance(page, list) else page.get("entries", [])
                if not page:
                    break
                for e in page:
                    if (e.get("data") or {}).get("order") == o and e.get("kind") in ("settle", "broken"):
                        found[e["kind"]] = e["seq"]
                after = page[-1]["seq"]
        except Exception:
            continue
        cache[o] = found
    try:
        cp.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass
    return {o: cache[o] for o in orders if cache.get(o)}


PRICE_SHOPPED = {"Gab7c8b3d", "G08f8a849", "G159be1f8"}  # 12-11 Top-10: eggs, rice 5kg, 취나물 compete at 0.97x median
RICE_STAGE2_SKU = "G08f8a849"  # 12-11 Wave-3: lift rice 5kg B/A to 1.04x median once velocity is proven (ours6>=3 or ours24>=10)
COMPETITIVE_STAPLES = {RICE_STAGE2_SKU, "G0746760c", "G00b8acf0", "G3c4127d8"}
PRICE_POLICY_VERSION = "2026-12-12-wave4"
GLOBAL_STOCK_CAP = 60
NON_CORE_STOCK_CAP = 30


def recommended_warranty_hours(item, now):
    """12-11 Wave-3 (4A): keep 24h warranty by default, but cap food expiring within <24h to remaining whole hours
    (min 1h) like #4 아마-ZONE so near-expiry units never trigger avoidable refund losses."""
    if not isinstance(item, dict):
        return 24
    if item.get("kind") == "goods":
        return 24
    exp_ts = item.get("expires_at")
    if isinstance(exp_ts, (int, float)) and exp_ts > 0:
        rem_h = (float(exp_ts) - float(now)) / 3600.0
        if rem_h < 24.0:
            return max(1, int(rem_h))
    return 24


def public_sales(now, ledger, window=86400):
    """Priced settlements only. A sealed or unrelated trade gives no grade-level price evidence."""
    for e in ledger:
        d = e.get("data") or {}
        if (e.get("kind") == "settle" and e.get("round", 4) == 4 and 0 <= now - e["ts"] <= window
                and not d.get("sealed") and d.get("sku") and d.get("grade") in ("A", "B", "C")
                and type(d.get("amount")) is int and d["amount"] > 0):
            yield e


def c_price(target, higher_prices, floor=1, *, endgame=False):
    """Do not force an inferior grade above either the listed or the planned A/B price."""
    if not higher_prices:
        return target
    upper = min(higher_prices)
    discounted = int(upper * 0.92)
    if target <= discounted or (not endgame and target < upper):
        return target
    return max(floor, discounted) if floor < upper else None


def staple_q30(sku, grade, prices):
    """Use the same observed lower percentile for retail pricing and quote limits."""
    if grade == "B" and sku in COMPETITIVE_STAPLES and len(prices) >= 12:
        return sorted(prices)[3 * (len(prices) - 1) // 10]


def closing_holds_clear(holds, now):
    """The desk clock runs behind the register. Require both expiry records to have passed."""
    if not isinstance(holds, dict):
        return False
    for uid, row in holds.items():
        if uid in ("_sold", "_cursor"):
            continue
        if not isinstance(row, dict) or not isinstance(row.get("checkout"), dict):
            return False
        expiry, checkout = row.get("expires_at"), row["checkout"]
        if (type(expiry) not in (int, float) or not math.isfinite(expiry) or not 0 < expiry <= now
                or checkout.get("unit") != uid or type(checkout.get("hold_until")) is not int
                or checkout["hold_until"] != int(expiry)):
            return False
    return True


def closing_tea_price(now, ledger, recent, item, batch, floor):
    """For the verified C tea lot, use B only to check for a price inversion."""
    sku = item["sku"]
    try:
        price = item["price"]
        if (not 0 < item["price_changed_at"] <= now-3600 or item.get("active", True) is not True
                or item.get("sellable", True) is not True or item["stock"] != len(batch)
                or item["seller_fee"] != price//100+210 or item["net_proceeds"] != price-item["seller_fee"]
                or item["expires_at"] != min(u["expires_at"] for u in batch)
                or item["expires_at"] <= now+21600
                or any(u["sku"] != sku or u["unit"] != uid for u, uid in zip(batch, item["units"]))):
            return
        if (not ledger or ledger[0]["ts"] > now-43100 or not 0 <= now-ledger[-1]["ts"] <= 300
                or any(b["seq"] != a["seq"]+1 for a, b in zip(ledger, ledger[1:]))):
            return
        holds = json.loads((R / "holds.json").read_text())
        if not closing_holds_clear(holds, now) or set(item["units"]).intersection(holds.get("_sold", [])):
            return
        c, b = recent.get((sku, "C"), []), recent.get((sku, "B"), [])
        for sales, minimum in ((c, 5), (b, 12)):
            if (len(sales) < minimum
                    or len({e["data"]["shop"] for e in sales if e["data"].get("shop")}) < 3):
                return
        med_b = int(statistics.median(e["data"]["amount"] for e in b))
        last = [e["data"]["amount"] for e in c if now-e["ts"] <= 3600]
        if not last or price*100 < med_b*120 or any(e["data"]["shop"] in (SHOP_URL, SHOP_NAME) for e in c):
            return
        # Even a returning buyer's 5% discount must leave the full 3% cost buffer.
        safe = math.ceil(floor*100/95)
        recent_c = int(statistics.median(last))
        reference = min(recent_c, int(statistics.median(e["data"]["amount"] for e in c)))
        target = max(safe, reference*97//100)
        if safe <= reference and price*75 <= target*100 <= price*98:
            return dict(target=target, floor=safe, median_b=med_b, market_b=len(b),
                        median_1h=recent_c, market_1h=len(last), eligible=len(batch),
                        endgame=True, slow=True, clearance=False, loss=0,
                        why="마감 전 둥굴레차 C의 최근 1시간·12시간 동급 정산가 대조. 단골 5% 할인 후에도 원가 완충 유지")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return


def _planned_prices(now, ledger, catalog_items):
    """Compute buffered targets without publishing another document during the hero audit."""
    try:
        units = (json.loads((R / "ops" / "shelf_units.json").read_text(encoding="utf-8")).get("units") or {})
    except (OSError, ValueError):
        units = {}
    from time_sale_bridge import _handler_floor
    ours6, ours24 = Counter(), Counter()
    recent = defaultdict(list)
    for e in public_sales(now, ledger):
        d = e["data"]
        key = d["sku"], d["grade"]
        if now - e["ts"] <= 43200:
            recent[key].append(e)
        if d.get("shop") == SHOP_URL:
            ours24[key] += 1
            if now - e["ts"] <= 21600:
                ours6[key] += 1
    hero = {r["sku"] for r in profit_pool(now, ledger)}
    slow_after = 86400
    hours_left = None
    try:     # 12-04 owner: in the last 48 h a slow item is marked down after 12 h
        end = json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))["round_end_estimate"]
        hours_left = (time.mktime(time.strptime(end, "%Y-%m-%d %H:%M")) - now) / 3600
        if hours_left <= 48:
            slow_after = 43200
    except (OSError, ValueError, KeyError):
        pass
    try:     # 12-04 owner: SKUs bought under the 1.03 cap (attach_grade_prices) sell at median x1.05
        upl = json.loads((R / "ops" / "price_uplift.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        upl = {}
    out = []
    prev_doc = {}
    try:     # 12-02 16:50 change control: a target moves at most once an hour and by 2% or more (buyers saw re-quotes)
        prev_doc = json.loads((R / "ops" / "price_targets.json").read_text(encoding="utf-8"))
        prev = {(t["sku"], t["grade"]): t for t in prev_doc.get("targets", [])
                if isinstance(t.get("target"), int)}
    except (OSError, ValueError):
        prev = {}
    same_policy = prev_doc.get("policy_version") == PRICE_POLICY_VERSION
    seen = Counter(u for x in catalog_items or [] for u in x.get("units") or [])
    batches = Counter((x.get("sku"), x.get("grade")) for x in catalog_items or [])
    for x in catalog_items or []:
        if (type(x.get("price")) is not int or x["price"] <= 0 or x.get("time_sale") or not x.get("units")
                or x.get("stock", len(x["units"])) != len(x["units"]) or any(seen[u] != 1 for u in x["units"])
                or batches[x.get("sku"), x.get("grade")] != 1
                or (x.get("expires_at") and x["expires_at"] <= now)):
            continue
        sku, grade = key = x["sku"], x.get("grade")
        sold = [e["data"] for e in recent[key]]
        # Every explicit correction is applied to the entire SKU/grade, including expensive lots.
        batch = [units.get(uid) or {} for uid in x["units"]]
        if any(type(u.get("cost")) is not int or u["cost"] <= 0 or u.get("sku", sku) != sku
               or u.get("grade", grade) != grade or u.get("unit", uid) != uid
               for uid, u in zip(x["units"], batch)):
            continue
        costs = [u["cost"] for u in batch]
        floor = math.ceil(_handler_floor(max(costs)) * 1.03)
        amounts = sorted(d["amount"] for d in sold)
        med = statistics.median(amounts) if amounts else None
        row = {"sku": sku, "grade": grade, "name": str(x.get("name"))[:20], "price": x["price"],
               "market_12h": len(sold), "median": int(med) if med else None, "floor": floor}
        if q30 := staple_q30(sku, grade, amounts):
            row.update(q30=q30, q30_eligible_units=sum(math.ceil(_handler_floor(c) * 1.03) <= q30 for c in costs))
        if hours_left is not None and 0 < hours_left <= ENDGAME_H:
            if (key == ("G0746760c", "C") and hours_left <= 1.5
                    and not any(t.get("sku") == sku and t.get("grade") != grade for t in catalog_items)
                    and not any(t.get("sku") == sku and t.get("grade") == grade and t.get("target") is None
                                for t in prev_doc.get("targets", []))):
                tea = closing_tea_price(now, ledger, recent, x, batch, floor)
                if tea:
                    out.append(dict(row, **tea))
                    continue
            # Apply the endgame turnover policy without assuming any score for unsold inventory.
            fh = _handler_floor(max(costs))
            m6 = [e["data"]["amount"] for e in recent[key] if now - e["ts"] <= 21600]
            ref = statistics.median(m6) if len(m6) >= 3 else statistics.median(d["amount"] for d in sold) if len(sold) >= 3 else None
            cut = 0.92 if hours_left <= 8 else 0.97
            tgt = int(ref * cut) if ref else int(x["price"] * (0.9 if hours_left <= 8 else 1))
            # stock_and_price accepts a target only at its own 12 h same-grade median x0.97 (floor) when it has that median:
            # a slow line rejects anything above it, a fresh line anything below it (rice C / 가자미 B stuck 12-05 23:50).
            accept = math.floor(med * 0.97) if med else None
            # Patch 4.3 waives unpaid storage at close. Only food expiring before then can clear at a loss.
            # Keep that estimate outside the tool's mandatory correction path.
            end_ts = now + hours_left * 3600
            exp_ts = x.get("expires_at")
            expires_before_close = isinstance(exp_ts, (int, float)) and exp_ts <= end_ts
            clear = (hours_left <= CLEAR_H and expires_before_close and x.get("kind") != "goods"
                     and all(u.get("kind") != "goods" for u in batch))
            if accept:
                tgt, lo = accept, (1 if clear else fh)
            else:
                tgt, lo = (int(x["price"] * 0.9) if clear else tgt), fh
            tgt = max(lo, min(tgt, x["price"]))
            if accept and tgt != accept and tgt != x["price"] and x["price"] >= lo:
                tgt = x["price"]          # anything else would be rejected; hold
            out.append({"sku": x["sku"], "grade": x.get("grade"), "name": str(x.get("name"))[:20], "price": x["price"],
                        "target": tgt, "slow": True, "endgame": True, "clearance": clear,
                        "why": (f"마감 {int(hours_left)}시간 전 만료 임박 식품 청산: 손실 한도 내에서만 폐기 방지 검토" if clear
                                else f"마감 {int(hours_left)}시간 전 회전 가격 {tgt}"
                                + f" (원가 하한 {fh} 유지)"),
                        "market_6h": len(m6), "median": int(ref) if ref else None, "floor": fh,
                        "loss": max(0, max(costs) - (tgt - tgt // 100 - 210))})
            continue
        age = min(now - float(u.get("supplied_at") or now) for u in batch)
        if age >= slow_after and sku not in hero and not ours24[key] and "q30" not in row:
            floor = math.ceil(_handler_floor(max(costs)) * 1.05)
            markdown = max(floor, int(med * 0.92)) if len(sold) >= 3 else floor
            tgt = min(markdown, x["price"]) if x["price"] >= floor else None
            out.append(dict(row, target=tgt, floor=floor, slow=True,
                            why=f"{int(age // 3600)}시간 보유·판매 0, 원가 하한+5% 이상에서만 인하"))
            continue
        if len(sold) < 5:
            # A/B is a fallback ceiling for C, never counted as observations of C.
            if grade == "C":
                ab = [e["data"]["amount"] for g in ("A", "B") for e in recent[sku, g]]
                if len(ab) >= 3:
                    out.append(dict(row, target=max(floor, int(statistics.median(ab) * 0.78)),
                                    ab_samples=len(ab), why="C등급 표본 부족, A/B 중간가×0.78 참고"))
            continue

        top_shop = Counter(d.get("shop") for d in sold).most_common(1)[0][0]
        lead = [d["amount"] for d in sold if d.get("shop") == top_shop]
        row["top_shop_median"] = int(statistics.median(lead)) if len(lead) >= 5 else None
        stale = age >= 21600 and not ours6[key]
        proven_rice = sku == RICE_STAGE2_SKU and not stale and (ours6[key] >= 3 or ours24[key] >= 10)
        if grade in ("A", "B") and proven_rice:
            mult = 1.06 if ours6[key] >= 3 and len(batch) == 1 else 1.04
            target = min(amounts[-1], int(med * mult))
            why = f"쌀 5kg 동급 판매 확인, 동급 최고 실거래가 이내에서 중간가×{mult:.2f}"
        elif "q30" in row:
            target, why = row["q30"], "동일 상품·등급 12시간 실거래 하위 30% 가격"
        elif sku in PRICE_SHOPPED and grade in ("A", "B"):
            if ours6[key] >= 3 and len(batch) == 1:
                target, why = int(med), "동급 판매 증가·재고 1개, 시장 중간가"
            else:
                target, why = int(med * 0.97), "인기 가격비교 품목, 시장 중간가×0.97"
        else:
            staple = sku in upl or sku in CORE_HOLD
            if stale and staple:
                target, why = int(med * 0.97), "핵심 품목 6시간 이상 미판매, 시장 중간가×0.97"
            elif ours6[key] >= 2 and len(batch) <= (2 if staple else 1):
                target, why = int(med * 1.03), "6시간 내 동급 판매 2개 이상·재고 부족, 시장 중간가×1.03"
            else:
                target, why = int(med), "같은 등급 시장 중간가"
        if target < floor:
            if floor > med or floor > x["price"]:
                target, why = None, "전량 안전 가격이 중간가 또는 게시가 초과, 강제 교정·추가 매입 보류"
            else:
                target, why = floor, "전량 원가 하한+3%"
        out.append(dict(row, target=target, why=why))

    cat_by_key = {(x.get("sku"), x.get("grade")): x for x in (catalog_items or []) if x.get("sku")}
    for t in out:
        key = t["sku"], t["grade"]
        item = cat_by_key[key]
        t["warranty_hours"] = recommended_warranty_hours(item, now)
        p0 = prev.get(key)
        t["set_at"] = now
        # A newly arrived lot can invalidate the previous price during the target buffer.
        if (same_policy and p0 and t["target"] and not t.get("endgame") and p0["target"] >= t["floor"]
                and (now - float(p0.get("set_at") or 0) < 3600
                     or abs(t["target"] - p0["target"]) * 100 < 2 * p0["target"])):
            if t["target"] != p0["target"]:
                t["why"] += f" (완충: 직전 목표 {p0['target']} 유지, 새 값 {t['target']})"
            t["target"], t["set_at"] = p0["target"], p0.get("set_at") or now

    by_key = {(t["sku"], t["grade"]): t for t in out}
    for t in out:
        item = cat_by_key[t["sku"], t["grade"]]
        if t["grade"] == "C" and t["target"]:
            better = [p for g in ("A", "B") if (x := cat_by_key.get((t["sku"], g))) and x.get("units")
                      and not x.get("time_sale") and (not x.get("expires_at") or x["expires_at"] > now)
                      for p in (x.get("price"), by_key.get((t["sku"], g), {}).get("target")) if p]
            bounded = c_price(t["target"], better, t["floor"], endgame=t.get("endgame"))
            if bounded != t["target"]:
                t["target"] = bounded
                if t.get("endgame"):
                    t["loss"] = 0
                t["why"] = "C등급은 전량 원가 하한을 지키며 상위 등급보다 낮게만 교정"
        if t["target"] and t["price"] != t["target"]:
            last = item.get("price_changed_at")
            if last and now - last < 3600:
                t["deferred"] = "가격 변경 후 60분 이내"
            elif abs(t["price"] - t["target"]) * 100 < 2 * t["price"]:
                t["deferred"] = "게시가 대비 변동 2% 미만"
    return out


def closing_rice_target(now, ledger, items, *, stock, restock, market_catalog):
    """Quote only a proven, stable B shelf when an already excluded costly unit is the entire gap."""
    from time_sale_bridge import _handler_floor
    sku = RICE_STAGE2_SKU

    def read(name):
        return json.loads((R / name).read_text(encoding="utf-8"))

    try:
        end = datetime.strptime(read("owner_limits.json")["round_end_estimate"], "%Y-%m-%d %H:%M")
        close = end.replace(tzinfo=KST).timestamp()
        if not 0 < close-now <= 4*3600 or sku in incoming_skus(restock):
            return None
        if (R / "ops/price_targets.json").exists():
            for old in read("ops/price_targets.json")["targets"]:
                if (old.get("sku"), old.get("grade")) == (sku, "B") and old.get("target") is None:
                    return None
        # The regular whole-lot path continues to reject unlisted or incoming stock.
        # Independently reconcile the shop's unit history back to the live count.
        book = read(".kit/desk_ledger.json")
        if (not ledger or ledger[0]["ts"] > now-43100 or not 0 <= now-ledger[-1]["ts"] <= 300
                or not ledger[0]["seq"] <= book["seq"] <= ledger[-1]["seq"]
                or any(b["seq"] != a["seq"]+1 for a, b in zip(ledger, ledger[1:]))):
            return None
        if any(e["seq"] > book["seq"] and (e.get("data") or {}).get("shop") in (SHOP_NAME, SHOP_URL)
               and e["kind"] in ("supply", "settle", "expire") for e in ledger):
            return None
        active = set()
        for ts, kind, data in book["rows"]:
            if kind == "supply" and data["sku"] == sku:
                batch = set(data["units"])
                if len(batch) != data["qty"] or active & batch or ts > now-3600:
                    return None
                active.update(batch)
            elif kind == "settle" and data.get("sku") == sku:
                if ts > now-3600:
                    return None
                active.discard(data["unit"])
            elif kind == "expire":
                active.difference_update(data["units"])
        holds = read("holds.json")
        if (not active or len(active) != stock.get(sku) or active.intersection(holds.get("_sold", []))
                or not closing_holds_clear(holds, now)):
            return None
        shelf = read("ops/shelf_units.json")["units"]
        hours, = [p["shelf_hours"] for p in market_catalog if p.get("sku") == sku]
        if type(hours) not in (float, int) or not math.isfinite(hours) or hours <= 0:
            return None
        rows = [r for r in items if r.get("sku") == sku]
        b, = [r for r in rows if r["grade"] == "B"]
        if (any(r["grade"] not in ("B", "C") or r.get("time_sale") or type(r["price"]) is not int
                or r.get("active", True) is not True or r.get("sellable", True) is not True
                or r["price"] <= 0 or not r["units"] or r["stock"] != len(r["units"]) for r in rows)
                or len(rows) > 2 or not 0 < b["price_changed_at"] <= now-3600):
            return None
        listed = [u for r in rows for u in r["units"]]
        excluded = active.difference(listed)
        if (not excluded or not set(listed) < active or len(set(listed)) != len(listed)
                or any(u in active for r in items if r.get("sku") != sku for u in r.get("units", []))):
            return None
        current = b["price"]
        for uid in active:
            u = shelf[uid]
            if u["unit"] != uid or u["sku"] != sku or type(u["cost"]) is not int or u["cost"] <= 0:
                return None
            ref = b if uid in excluded else next(r for r in rows if uid in r["units"])
            floor = _handler_floor(u["cost"])
            if (floor > ref["price"]) != (uid in excluded):
                return None
            for at in (now, close):
                left = (u["expires_at"]-at)/(hours*3600)
                grade = "B" if .45 <= left < .8 else "C" if 0 < left < .45 else None
                if grade != ref["grade"]:
                    return None
        if any(r["expires_at"] != min(shelf[u]["expires_at"] for u in r["units"]) for r in rows):
            return None
        sales = [e for e in public_sales(now, ledger, 43200)
                 if (e["data"]["sku"], e["data"]["grade"]) == (sku, "B")]
        recent = [e["data"] for e in sales if now-e["ts"] <= 10800]
        prices = [e["data"]["amount"] for e in sales]
        q30 = staple_q30(sku, "B", prices)
        if not q30 or len(recent) < 5 or len({r.get("shop") for r in recent if r.get("shop")}) < 3:
            return None
        med, short = int(statistics.median(prices)), int(statistics.median(r["amount"] for r in recent))
        floor = math.ceil(max(_handler_floor(shelf[u]["cost"]) for u in b["units"]) * 1.03)
        lower = max([floor, math.ceil(med*.92)] + [r["price"]+1 for r in rows if r["grade"] == "C"])
        if lower > current:
            return None
        target = max(lower, min(current, q30, short))
        if (current-target)*100 < 2*current:
            target = current
        return dict(sku=sku, grade="B", name=b["name"][:20], price=current, target=target,
                    floor=floor, loss=0, endgame=True, market_12h=len(prices), median=med, q30=q30,
                    market_3h=len(recent), median_3h=short, set_at=now, eligible=len(b["units"]),
                    excluded=len(excluded), warranty_hours=recommended_warranty_hours(b, now),
                    why="마감 전 쌀 B의 검증된 기존 진열분만 동급 12시간 하위 30%와 3시간 중앙값 비교. 고원가 미진열분 제외")
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        return None


def settled_tea_offer(now, ledger, items, *, stock, restock, market_catalog):
    """Retain the price after a proven two-to-one tea sale, pending a fresh catalog."""
    from time_sale_bridge import _handler_floor
    sku = "G0746760c"

    def read(path):
        return json.loads((R / path).read_text(encoding="utf-8"))

    try:
        end = datetime.strptime(read("owner_limits.json")["round_end_estimate"], "%Y-%m-%d %H:%M")
        if (not 0 < end.replace(tzinfo=KST).timestamp()-now <= 5400 or stock.get(sku) != 1
                or not ledger or ledger[0]["ts"] > now-43100 or not 0 <= now-ledger[-1]["ts"] <= 300
                or any(b["seq"] != a["seq"]+1 for a, b in zip(ledger, ledger[1:]))):
            return
        item, = [i for i in items if i.get("sku") == sku]
        price = item["price"]
        if (item["grade"] != "C" or item["stock"] != 2 or len(item["units"]) != 2
                or item.get("active", True) is not True or item.get("sellable", True) is not True
                or item.get("time_sale") or type(price) is not int or item["seller_fee"] != price//100+210
                or item["net_proceeds"] != price-item["seller_fee"]):
            return
        sale, = [e for e in public_sales(now, ledger, 3600) if e["data"].get("shop") == SHOP_URL
                 and e["data"]["sku"] == sku and e["data"].get("unit") in item["units"]]
        d = sale["data"]
        if (d["grade"] != "C" or d["expires_at"] != item["expires_at"] or d["amount"] != price
                or d["shop_fee"] != item["seller_fee"] or item["price_changed_at"] > sale["ts"]):
            return
        uid, = set(item["units"]) - {d["unit"]}
        holds = read("holds.json")
        if not closing_holds_clear(holds, now) or uid in holds.get("_sold", []):
            return
        unit = read("ops/shelf_units.json")["units"][uid]
        if (unit["unit"] != uid or unit["sku"] != sku or unit["expires_at"] <= now+21600
                or type(unit["cost"]) is not int or unit["cost"] <= 0):
            return
        remaining = dict(item, units=[uid], stock=1, expires_at=unit["expires_at"])
        verified = price_inventory([remaining if x is item else x for x in items], stock, restock,
                                   now=now, market_catalog=market_catalog)
        floor = math.ceil(math.ceil(_handler_floor(unit["cost"])*1.03)*100/95)
        if remaining not in verified or price < floor:
            return
        return dict(sku=sku, grade="C", name=item["name"][:20], price=price, target=price, loss=0,
                    sale_seq=sale["seq"], eligible=1, floor=floor, endgame=True, set_at=now,
                    warranty_hours=recommended_warranty_hours(remaining, now),
                    why="공개 정산으로 빠진 차 1개를 대조해 남은 1개의 기존 판매가 유지")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return


def price_targets(now, ledger, catalog_items, *, closing=None, settled=None):
    """12시간 동급 실거래와 진열 단위별 원가를 확인해 판매 목표가를 계산한다."""
    out = _planned_prices(now, ledger, catalog_items)
    for extra in (closing, settled):
        if extra and not any(item.get("sku") == extra["sku"] for item in catalog_items or []):
            out.append(extra)
    doc = {"at": time.strftime("%F %H:%M", time.localtime(now)), "policy_version": PRICE_POLICY_VERSION,
           "rule": price_targets.__doc__.strip().splitlines()[0], "targets": out}
    publish_prices(doc)
    return out


def publish_prices(doc):
    tmp = R / "ops" / "price_targets.json.tmp"
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(R / "ops" / "price_targets.json")


def withdraw_changed_prices(report, cache, stock):
    """A refreshed shortage can make a previously verified whole-lot price unsafe."""
    changed = incoming_skus(report["restock"])
    changed.update(k for k, v in cache.get("priced_stock", {}).items() if stock.get(k) != v)
    if not changed:
        return
    try:
        doc = json.loads((R / "ops/price_targets.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    keep = [t for t in doc["targets"] if t["sku"] not in changed]
    if len(keep) == len(doc["targets"]):
        return
    publish_prices(dict(doc, targets=keep))
    targets = cache["price_rows"] = [t for t in cache.get("price_rows", []) if t["sku"] not in changed]
    report["hero_prices"] = hero_prices(cache["at"], cache["ledger"], [], targets)
    report.pop("price_note", None)
    problems = report.get("problems", [])
    report["problems"] = [p for p in problems if not p.startswith(("목표가와 ", "회전 가격 적용 대상은 "))]
    message = price_correction(targets)
    if message and not price_changes(targets):
        report["price_note"] = message
    elif message and any(p.startswith("목표가와 ") for p in problems):
        report["problems"].append(message)


def fresh_supply_window(now, clock):
    if not isinstance(clock, dict):
        return False
    at, start, end = (clock.get(key) for key in ("at", "opens_at_ts", "closes_at_ts"))
    return (type(at) in (int, float) and 0 <= now - at <= 180 and type(start) is int
            and type(end) is int and 0 < start < end and now < end)


def supply_window(now, ledger):
    """Only the fresh official clock carries order boundaries. Ledger estimates are for display."""
    try:
        c = json.loads((R / "ops" / "market_clock.json").read_text(encoding="utf-8"))
        if fresh_supply_window(now, c) and c.get("next_open"):
            start, end = c["opens_at_ts"], c["closes_at_ts"]
            return {"at": c["at"], "last_open": c.get("opened_at", ""), "period_s": c["period_s"],
                    "next_open": c["next_open"], "next_open_ts": c["next_open_ts"], "open_now": start <= now,
                    "opens_at_ts": start, "closes_at_ts": end}
    except (OSError, TypeError, ValueError, KeyError):
        pass
    ts = sorted(e["ts"] for e in ledger if e.get("kind") == "supply" and now - e["ts"] <= 4 * 3600)
    starts = [t for i, t in enumerate(ts) if i == 0 or t - ts[i - 1] > 300]
    if len(starts) < 3:
        return None
    gaps = [b - a for a, b in zip(starts, starts[1:]) if 600 <= b - a <= 2400]
    if not gaps:
        return None
    period = statistics.median(gaps)
    nxt = starts[-1]
    while nxt <= now - 60:
        nxt += period
    return {"last_open": time.strftime("%H:%M:%S", time.localtime(starts[-1])), "period_s": int(period),
            "next_open": time.strftime("%H:%M:%S", time.localtime(nxt)), "next_open_ts": int(nxt)}


def customer_supply(now):
    """The forged handler reads supply.opens_at for its 'next window, arrival unconfirmed' reply."""
    try:
        c = json.loads((R / "ops/market_clock.json").read_text(encoding="utf-8"))
        if 0 <= now - c["at"] <= 180 and now < c["opens_at_ts"] < c["closes_at_ts"]:
            return {"opens_at": c["opens_at_ts"], "closes_at": c["closes_at_ts"]}
    except (OSError, TypeError, ValueError, KeyError):
        pass
    return {}


BUY_CANDIDATES = "공급창 매입 후보"


def restock_guidance(now, rows, window, hours_left):
    """An official opening and verified order are both required, even for advance notice."""
    from hermes_loop import tail_jsonl, verified_supply_result, window_buy_results
    if not fresh_supply_window(now, window) or type(hours_left) not in (int, float) or not math.isfinite(hours_left):
        return
    start, end = window["opens_at_ts"], window["closes_at_ts"]
    decision = max(now, start)
    if decision + 10 >= end or hours_left * 3600 - (decision - now) <= 43200:
        return
    try:
        opens, closes = (datetime.fromtimestamp(ts, KST).strftime("%H:%M:%S") for ts in (start, end))
    except (OSError, OverflowError, ValueError):
        return
    # A quote sent before opening may already have received 429. Only
    # attribute it to this opening if these exact bounds had been observed.
    observed = window.get("first_observed_at", window["at"])
    steps = tail_jsonl(R / "logs/react.jsonl", min(observed, start, now - 10))
    early_429 = set()
    for step in steps:
        args = step.get("args")
        if (observed <= step["ts"] < start and step["ts"] <= now and step.get("action") == "pay_guard"
                and isinstance(args, dict) and args.get("mode") == "buy"):
            result = verified_supply_result(step.get("observation"))
            sku = args.get("sku") or args.get("item")
            if isinstance(sku, str) and result and result.get("status") == 429:
                early_429.add(sku)
    attempted, retry = set(), set()
    if now >= start:
        if any(now - step["ts"] < 10 and step.get("action") == "pay_guard"
               and isinstance(step.get("args"), dict) and step["args"].get("mode") == "buy" for step in steps):
            return  # One interval across every SKU, including refused quotes.
        attempted, _, retry, unresolved = window_buy_results(steps, start)
        if unresolved:
            return  # A tool failure can still carry payments_sent in the kit's outer result.
    candidates = []
    for row in rows:
        sku, qty = row.get("sku"), row.get("estimated_order_qty")
        single = row.get("estimated_single_margin") or 0
        if (not sku or sku in early_429 or "중지" in row.get("verdict", "") or not row.get("price_caps")
                or type(qty) is not int or not 1 <= qty <= 3 or (row.get("estimated_lot_margin") or 0) <= 0
                or qty != row.get("target_held", 0) - row.get("held_now", 0) or (qty == 1 and single <= 0)):
            continue
        if sku not in attempted:
            candidates.append(sku)
        elif sku in retry and single > 0:
            candidates.append(f"{sku}(결제 전 원가 거절, 1개로 한 번만 재검토)")
    if candidates:
        # status exposes only the first 110 characters. Both times are host-adjusted, even across midnight.
        phase = "개장 전 준비만" if now < start else "직전 재확인"
        return (f"{BUY_CANDIDATES} KST {opens}~{closes} open=true·잔여>10초만 · {phase} · "
                + ", ".join(candidates[:5])
                + ". 공식 개장·마감 시각과 최신 restock을 다시 확인. 전 품목 견적 간격 10초 이상, "
                "마감 10초 전부터 중지. 현재 부족분과 흑자 검증 수량 이내에서만 pay_guard 판단. 429면 해당 품목은 다음 창까지 보류")


def stop_new_buys(report):
    """Retain customer, warranty, wallet and loss warnings while buying is disabled."""
    report["restock"] = [
        dict(r, target_held=r.get("held_now", 0), ask_demand=0, verdict="매입 중지, 마감 12시간 이내")
        if r.get("target_held", 0) > r.get("held_now", 0) else r for r in report.get("restock", [])]
    disabled = (BUY_CANDIDATES, "운영 한도 먼저 갱신", "에이전트 회당 매입 한도가 0", "E-13", "E-15",
                "재매입", "매입 상한")
    report["problems"] = [p for p in report.get("problems", [])
                          if not any(s in p for s in disabled) and not re.match(r"^\[S\d+ pay_guard\]", p)]


def update_supply_guidance(report, now, ledger, hours_left):
    previous = report.get("supply_window")
    if "supply_window" not in report:  # A full run starts a new report.
        try:
            saved = json.loads((R / "harness_check.json").read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                previous = saved.get("supply_window")
        except (OSError, ValueError):
            pass
    window = report["supply_window"] = supply_window(now, ledger)
    if (fresh_supply_window(now, window) and isinstance(previous, dict)
            and all(previous.get(k) == window[k] for k in ("opens_at_ts", "closes_at_ts"))):
        # Preserve attribution only. The current sample alone controls freshness.
        sample = previous.get("at")
        first = previous.get("first_observed_at", sample)
        if (type(first) in (int, float) and type(sample) in (int, float) and 0 < first <= sample <= window["at"]
                and first < min(window["at"], window["opens_at_ts"])):
            window["first_observed_at"] = first
    problems = report.get("problems", [])
    fresh = [p for p in problems if not p.startswith(BUY_CANDIDATES)]
    from supply_review import review
    preview = review(R, now).preview(report.get("restock", []), R, now)
    message = restock_guidance(now, preview, window, hours_left)
    if message:
        from hermes_loop import load_overrides, rank
        # Short refreshes reuse an ordered report. Never move existing work or
        # decorate locks a second time when a quote interval ends.
        overrides = load_overrides(R)
        priority = rank(message, overrides)[0]
        pos = 0
        for i, problem in enumerate(fresh):
            if re.match(r"^\[S[2-9] \w+\] \(forge 잠금", problem):
                break
            if problem.startswith("[S1 ") or rank(problem, overrides)[0] <= priority:
                pos = i + 1
        fresh.insert(pos, message)
    report["problems"] = fresh


def profit_pool(now, ledger):
    """11-30 11:00 owner: pick the core items by what the MARKET earns on them, not by how often they sell. From the last
    24 h of settles (price) and supply events (unit cost): profit per unit = median price - 1% - 210 - median cost.
    Rice 5kg: 300 a day x ~4,000 = 1.2M a day and no expiry, five times the next item. Perishables that expired a lot
    (expire/settle > 15%) are left out. Returns [{sku, name, per_day, unit_profit, pool, expired, hold}]."""
    sale, cost, name, exp = defaultdict(list), defaultdict(list), {}, Counter()
    for e in ledger:
        if now - e.get("ts", 0) > 86400:
            continue
        d = e.get("data") or {}
        if e.get("kind") == "settle" and isinstance(d.get("amount"), int):
            sale[d.get("sku")].append(d["amount"])
            name[d.get("sku")] = str(d.get("name") or "")[:20]
        elif e.get("kind") == "supply" and d.get("qty") and isinstance(d.get("total"), (int, float)):
            cost[d.get("sku")].append(d["total"] / d["qty"])
        elif e.get("kind") == "expire":
            for k in d.get("skus") or []:
                exp[k] += 1
    out = []
    for k, v in sale.items():
        if len(v) < 15 or not cost.get(k):
            continue
        pr = statistics.median(v)
        unit = int(pr - pr // 100 - 210 - statistics.median(cost[k]))
        if unit <= 0 or exp[k] > 0.15 * len(v):
            continue
        hold = 8 if exp[k] == 0 and len(v) >= 100 else 4   # never expires and sells 100+ a day: keep a deep shelf
        out.append({"sku": k, "name": name[k], "per_day": len(v), "unit_profit": unit, "pool": unit * len(v),
                    "expired": exp[k], "hold": hold})
    out.sort(key=lambda r: -r["pool"])
    return out[:HERO_N]


def demand_targets(now, ledger, catalog):
    """12-01 22:00 owner ('쿠팡식 수요 예측'): per-SKU stock targets from ops/demand_signal.py (market settles x our
    visit share, forum posts where buyers found nothing, regulars due to rebuy, newsvendor on margin vs storage+expiry).
    Starts the background forum extraction for the next run. DEMAND_TARGETS=0 turns it off (old fixed staple goals)."""
    import os
    if os.environ.get("DEMAND_TARGETS", "1") == "0":
        return {}
    try:
        sys.path.insert(0, str(R / "ops"))
        import demand_signal as ds
        ds.refresh_async(get)
        return {r["sku"]: r for r in ds.write(now, ledger, catalog).get("rows") or []}
    except Exception as e:      # the harness must still write its file
        print(f"[harness] demand_signal: {type(e).__name__}: {e}", flush=True)
        return {}


def overstock_items():
    """12-01 22:00: SKUs we hold 2+ above the demand target (ops/demand_signal.json), with the storage they burn per
    hour, so the agent sells them first (time sale, forum pitch) and stops buying them."""
    try:
        d = json.loads((R / "ops" / "demand_signal.json").read_text(encoding="utf-8"))
        me = next(x for x in get("/api/shops")["shops"] if x.get("name") == SHOP_NAME)
    except (OSError, ValueError, StopIteration, KeyError):
        return []
    stock = {k: int(v or 0) for k, v in (me.get("stock") or {}).items()}
    over = []
    for r in d.get("rows") or []:
        x = stock.get(r["sku"], 0) - r["target"]
        if x >= 2:
            over.append({"sku": r["sku"], "name": r["name"], "held": stock[r["sku"]], "target": r["target"],
                         "estimated_hourly_storage": x * r["unit_cost"] * 0.005 if r.get("kind") == "goods" else 0})
    return sorted(over, key=lambda item: item["estimated_hourly_storage"], reverse=True)


def overstock(over=None):
    if over is None:
        over = overstock_items()
    if not over:
        return []
    storage = int(sum(r["estimated_hourly_storage"] for r in over))
    lines = [f"{r['name'][:14]} {r['held']}개(목표 {r['target']})" for r in over[:5]]
    return [f"수요 예측보다 많이 보유(시간당 보관료 약 {storage}): " + ", ".join(lines)
            + " → 이 SKU는 매입 말고 먼저 팔 것(포럼 답글, 12시간 내 만료분은 타임세일)"]


def c_unwanted(by, sku):
    """True when the market does not buy this SKU's C grade (by: (sku, grade) -> 24 h settle amounts)."""
    c = len(by[(sku, "C")])
    return c < C_MIN_SETTLES or c < C_MIN_SHARE * sum(len(by[(sku, g)]) for g in ("A", "B", "C"))


def dead_c_units(ledger, now, root=None):
    """Our C units of SKUs whose C grade the market does not buy: they sit on the shelf and must not count as stock.
    12-07 16:40: rice 5 kg held 2 C + 1 B, so target 3 looked met and the B the buyers want (221/24 h) was never bought."""
    by = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("sku") and d.get("grade") in ("A", "B", "C") and 0 <= now - e["ts"] <= 86400:
            by[(d["sku"], d["grade"])].append(d.get("amount"))
    try:
        items = json.loads(((root or R) / "public/catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return {}
    out = Counter()
    for x in items:
        if isinstance(x, dict) and x.get("grade") == "C" and x.get("sku") and c_unwanted(by, x["sku"]):
            out[x["sku"]] += len(x.get("units") or []) or int(x.get("stock") or 0)
    return out


def restock(now, ledger, catalog, shop=None, forecast=None):
    from demand_signal import expected_price, lot_margin, stock_plan
    from pack_demand import requests_pack, specifies_pack
    asks = Counter()
    for r in lines(R / "wanted.jsonl"):
        if now - float(r.get("ts") or r.get("at") or 0) <= 86400:     # v40 writes "at", v12-v34 wrote "ts"
            item = str(r.get("item") or "")
            k = next((k for k in KEYS if k in item or (k == "계란" and ("달걀" in item or "유정란" in item))), None)
            asks[k or item[:12]] += 1
    direct, missed = buyer_requests(now)
    for k, requests in direct.items():
        if k in KEYS:
            asks[k] = max(asks[k], len(requests))
    names = {x["sku"]: x.get("name", "") for x in catalog}
    price, cost, ours_exp, ours_sold, held = defaultdict(list), defaultdict(list), Counter(), Counter(), Counter()
    me = registered_shop() if shop is None else shop
    if not isinstance(me.get("stock"), dict) or any(type(q) is not int or q < 0 for q in me["stock"].values()):
        return []
    for sku, q in (me.get("stock") or {}).items():
        k = next((k for k in KEYS if k in names.get(sku, "")), None)
        if k:
            held[k] += q
    for e in ledger:
        d = e.get("data") or {}
        n = d.get("name") or names.get(d.get("sku"), "")
        k = next((k for k in KEYS if k in n), None)
        if e.get("kind") == "settle" and k and d.get("grade") == "B" and now - e["ts"] <= 43200:
            price[k].append(d.get("amount") or 0)
        if e.get("kind") == "settle" and k and d.get("shop") == SHOP_URL and now - e["ts"] <= 86400:
            ours_sold[k] += 1
        if e.get("kind") == "supply" and d.get("qty"):
            k = next((k for k in KEYS if k in names.get(d.get("sku"), "")), None)
            if k:
                cost[k].append(d["total"] / d["qty"])
        if e.get("kind") == "expire" and d.get("shop") == SHOP_NAME and now - e["ts"] <= 86400:
            for s in d.get("skus") or []:
                k = next((k for k in KEYS if k in names.get(s, "")), None)
                ours_exp[k or s] += 1
    rows = []
    # 12-01 owner (top-3 benchmark): (1) items buyers asked us for and got 'none' come first, (2) the market's 6 best
    # sellers are kept on the shelf at 3-5 units each (expiry within max_loss_per_day). Each row carries ask_demand =
    # target_held so pay_guard v16+ (fresh cap = max(sold, ask_demand) - held) lets the buy through without a re-forge.
    front, fskus = [], set()
    try:
        hours_left = (time.mktime(time.strptime(json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))["round_end_estimate"],
                                                "%Y-%m-%d %H:%M")) - now) / 3600
    except (OSError, ValueError, KeyError, TypeError):
        hours_left = None
    sales24 = list(public_sales(now, ledger))
    by_sku = Counter(e["data"]["sku"] for e in sales24)
    # 12-09 10:50 owner: 가자미 bought 17 (108,927) / sold 10 (33,139, mostly C time sales at ~1,046) / expired 6 in 24 h;
    # the time sales raised our24 and with it the cap. Only sales at or above our unit cost count as sell-through, and a
    # SKU whose expiries + loss sales match its full-price sales is not restocked (LOSS_STOP).
    our_cost = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if (e.get("kind") == "supply" and 0 <= now - e["ts"] <= 86400
                and d.get("shop") in (SHOP_URL, SHOP_NAME) and d.get("qty") and isinstance(d.get("total"), (int, float))):
            our_cost[d.get("sku")].append(d["total"] / d["qty"])
    try:
        seen_units = json.loads((R / "ops/shelf_units.json").read_text(encoding="utf-8")).get("units") or {}
    except (OSError, ValueError):
        seen_units = {}
    our24, lossy24 = Counter(), Counter()
    for e in sales24:
        d = e["data"]
        if d.get("shop") != SHOP_URL:
            continue
        sku, amt = d["sku"], d["amount"]
        unit = seen_units.get(d.get("unit")) or {}
        purchase = unit.get("cost") if unit.get("sku") == sku else None
        if not purchase and our_cost[sku]:
            purchase = statistics.median(our_cost[sku])
        if purchase:
            proceeds = amt - d.get("shop_fee", amt // 100 + 210)
            (lossy24 if proceeds <= purchase else our24)[sku] += 1
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "expire" and 0 <= now - e["ts"] <= 86400 and d.get("shop") == SHOP_NAME:
            lossy24.update(d.get("skus") or [])
    ledger_name = {}
    for e in ledger:
        d = e.get("data") or {}
        if d.get("sku") and d.get("name"):
            ledger_name.setdefault(d["sku"], str(d["name"]))
    mine = me["stock"]
    total_held = sum(int(v or 0) for v in mine.values())
    if total_held >= GLOBAL_STOCK_CAP or (hours_left is not None and hours_left <= 2):
        return []
    non_core_held = sum(int(v or 0) for k, v in mine.items() if k not in CORE_HOLD)
    non_core_paused = non_core_held >= NON_CORE_STOCK_CAP
    dead_c = dead_c_units(ledger, now)
    ours = sold_recent(now, ledger)
    dem = demand_targets(now, ledger, catalog) if forecast is None else forecast
    product_names = {**ledger_name, **{sku: name for sku, name in names.items() if name}}
    gone24 = Counter(s for e in ledger if e.get("kind") == "expire" and 0 <= now - e["ts"] <= 86400
                     for s in (e.get("data") or {}).get("skus") or [])
    life = shelf_life_h()
    life.update({x["sku"]: x["shelf_hours"] for x in catalog if type(x.get("shelf_hours")) in (int, float)})
    popular = [(sku, nm, n) for sku, nm, n in staples(now, sales24)
               if sku in CORE_HOLD or (not non_core_paused and (sku in ours or (n >= 100 and gone24[sku] <= 0.1 * n)))]
    seen_pop = {sku for sku, _, _ in popular}
    for sku in CORE_HOLD:
        if sku not in seen_pop and (sku in dem or by_sku.get(sku, 0) > 0):
            popular.append((sku, product_names.get(sku, sku), by_sku.get(sku, 0)))
            seen_pop.add(sku)
    staple_skus = {sku for sku, _, _ in popular}

    def forecast_price(sku, uplift):
        d = dem[sku]
        if uplift and d.get("median_b"):
            return expected_price(d, int(d["median_b"] * UPLIFT), UPLIFT_SELL)
        return d["expected_sale_price"]

    def viable(sku, qty, uplift=False):
        d = dem.get(sku)
        if not d or "order_cost" not in d:  # missing supply history or pre-upgrade forecast: quote decides
            return not d or d.get("net_margin", 1) > 0
        return lot_margin(d, qty, forecast_price(sku, uplift)) > 0
    from hermes_loop import HISTORY_WINDOW, buy_history_preferences, load_clock, tail_jsonl
    recent = tail_jsonl(R / "logs/react.jsonl", now - HISTORY_WINDOW)
    preferences = buy_history_preferences(recent, now, load_clock(R).get("period_s", 1200))
    grade_counts = Counter((e["data"]["sku"], e["data"]["grade"]) for e in sales24)
    priced = {sku for (sku, grade), count in grade_counts.items() if grade == "B" or (grade in ("A", "C") and count >= 3)}
    for k, requests in sorted(missed.items(), key=lambda pair: -len(pair[1])):
        pending = requests.copy()
        def eligible(sku, buyers):
            if mine.get(sku, 0):
                return True
            specific = any(requests_pack(pending[b]) for b in buyers)
            uplift = uplift_ok({"staple": sku in staple_skus, "name": product_names[sku]})
            return ((not non_core_paused or sku in CORE_HOLD) and sku in priced and viable(sku, 1, uplift)
                    and (len(buyers) >= 4 or sku in ours or
                         (specific and by_sku[sku] >= 3 and gone24[sku] <= by_sku[sku] * WIDE_MAX_EXP)))
        while pending and len(front) < 5 and (hours_left is None or hours_left > 12):
            matched, sales, sku = restock_candidate(k, pending, product_names, by_sku, stock=mine,
                                                   preferences=preferences, eligible=eligible)
            if not sku:
                break
            name = product_names[sku]
            for buyer in matched:
                del pending[buyer]
            nb = len(matched)
            if mine.get(sku, 0) or sku in fskus:
                continue
            fskus.add(sku)
            front.append({"item": sku, "sku": sku, "name": name[:60], "missed_buyers_24h": nb,
                          "held_now": 0, "target_held": 1, "ask_demand": 1, "missed": True,
                          "verdict": f"손님 {nb}명이 찾았는데 없었음('{k}') → 목표 보유 1개 "
                                     f"(규격 일치, 시장 24h {sales}건 판매)"})
    for sku, nm, n in popular:
        # 12-01 14:40: only best sellers WE have sold in 48 h. 12-04 10:30 owner (copy the leaders: ddolcom holds 13 of
        # the top 15, we 4): a best seller the market rarely lets expire (<= 10% of its settles) is kept at 1 unit too.
        h = mine.get(sku, 0)
        goal = 5 if n >= 200 else 4 if n >= 100 else 3
        d = dem.get(sku)
        if d:
            if sku in CORE_HOLD:
                # A ceiling only. Price and profit are checked on the affordable shortage below.
                goal = CORE_HOLD[sku]
            else:
                plan = d
                if "order_cost" in d and d.get("median_b") and uplift_ok({"staple": True, "name": nm, "market_settles_24h": n}):
                    plan = stock_plan(d, forecast_price(sku, True))
                goal = max(1, plan["target"]) if plan["net_margin"] > 0 else 0
                if goal and n >= 50:
                    goal = max(goal, MIN_HOLD_150 if n >= 150 else MIN_HOLD_50)
        long_lived = is_long_lived_for_close(sku, life, hours_left)
        if hours_left is not None and hours_left <= 36:      # Patch 4.3 (5A): taper only perishables expiring before close
            if long_lived:
                goal = 0 if hours_left <= 2 else (min(goal, 2) if hours_left <= 4 else goal)
            else:
                goal = 0 if hours_left <= 12 else min(goal, 2)
        if sku not in ours:      # 12-10: CORE_HOLD starts at up to 2 units (spreads 420 network fee); others 1 unit
            goal = min(goal, 2 if sku in CORE_HOLD else 1)
        if SELL_THROUGH_CAP and goal:
            # 12-08 14:40 owner ("순위를 높여라"): the 12-07 floors (4/6) bought 30 lots (309,248) in 24 h against 15
            # sales (104,503). Limit the floor to twice what we sold in 24 h (min 2).
            goal = min(goal, max(2, 2 * our24[sku]))
        if sku in fskus:
            missed_row = next(r for r in front if r["sku"] == sku)
            missed_row.update(staple=True, market_settles_24h=n, target_held=goal, ask_demand=min(goal, 3))
            missed_row["verdict"] = f"품절 문의 {missed_row['missed_buyers_24h']}명 · 시장 24h {n}건 판매 → 목표 보유 {goal}개"
            continue
        fskus.add(sku)
        # 12-09: dead C units used to be added on top of the goal, so the more C sat unsold, the more B we bought (가자미).
        # They count as held now; they leave through time sales.
        dead = min(h, dead_c.get(sku, 0)) if goal and not LOSS_STOP else 0
        if h - dead >= goal:
            continue
        front.append({"item": sku, "sku": sku, "name": nm[:60], "market_settles_24h": n, "held_now": h,
                      "target_held": goal + dead, "ask_demand": min(goal, 3), "staple": True,
                      **({"dead_c_held": dead} if dead else {}),
                      **({"median_b": d["median_b"], "demand": f"예상 수요 {d['lam']}개 · 목표 {goal}개"} if d else {}),
                      "verdict": f"인기 상시 진열 → 목표 보유 {goal}개 (시장 24h {n}건 판매, 보유 {h}개"
                                 + (f", 안 팔리는 C {dead}개 제외" if dead else "") + "): 공급창마다 채울 것, A·B등급만(C 상한 1), "
                                 + (f"예측 수요 {d['lam']}개" if d else "폐기는 max_loss_per_day 안에서 감수(12-01 주인: 상위 3곳 벤치마킹)")})
    for sku, d in dem.items():
        # A matching pack may have positive one-unit profit even when the forecast rounds to zero.
        trial = (not mine.get(sku) and d.get("forum_pack_unmet_6h", 0) > 0 and by_sku[sku] >= 3
                 and sku in life and life[sku] <= PERISHABLE_TRIAL_H and viable(sku, 1))
        if ((non_core_paused and sku not in CORE_HOLD) or sku in fskus
                or (not trial and (d["target"] < 1 or d["net_margin"] <= 0))):
            continue
        new = sku not in ours
        if new and not trial and not (d["forum_unmet_6h"] >= 3 and d["market_24h"] >= 20):
            continue
        goal = 1 if new or trial else d["target"]
        if hours_left is not None and hours_left <= 36:
            if is_long_lived_for_close(sku, life, hours_left):
                goal = 0 if hours_left <= 2 else (min(goal, 2) if hours_left <= 4 else goal)
            else:
                goal = 0 if hours_left <= 12 else min(goal, 2)
        h = mine.get(sku, 0)
        fskus.add(sku)
        if h >= goal:
            continue
        front.append({"item": sku, "sku": sku, "name": d["name"], "held_now": h, "target_held": goal,
                      "ask_demand": min(goal, 3), "median_b": d["median_b"], "our_sold_24h": d["ours_24h"],
                      "forum_unmet_6h": d["forum_unmet_6h"], "demand": d["why"],
                      "verdict": f"수요 예측 매입 → 목표 보유 {goal}개 (보유 {h}개){' · 새 품목 1개 시험' if new else ''}: {d['why']}"})
    # 12-08 14:40 owner ("품목을 늘려라"): 17 lines vs the leaders' 32, but the top-15 SKUs we lack (취나물, 둥굴레차,
    # 두부, 시금치) lose 250-620 per unit at our cost. Widen with what pays instead: a SKU the demand model prices at
    # WIDE_MIN_NET+ per unit, that the market sold WIDE_MIN_MARKET+ times in 24 h, lets expire <= WIDE_MAX_EXP of that,
    # and keeps WIDE_MIN_LIFE_H+ on the shelf: one trial unit each, at most WIDE_N new lines at a time.
    wide = 0
    for sku, d in sorted(dem.items(), key=lambda kv: -kv[1]["net_margin"]):
        if non_core_paused or wide >= WIDE_N or (hours_left is not None and hours_left <= 36):
            break
        if (sku in fskus or sku in ours or mine.get(sku, 0) or d["net_margin"] < WIDE_MIN_NET
                or by_sku[sku] < WIDE_MIN_MARKET or gone24[sku] > WIDE_MAX_EXP * by_sku[sku]
                or (life[sku] < WIDE_MIN_LIFE_H if sku in life else gone24[sku] > 0.10 * by_sku[sku])):
            continue
        fskus.add(sku)
        wide += 1
        front.append({"item": sku, "sku": sku, "name": d["name"], "held_now": 0, "target_held": 1, "ask_demand": 1,
                      "median_b": d["median_b"], "widen": True,
                      "verdict": f"품목 확장 시험 1개: 개당 예상 이윤 {int(d['net_margin']):,}, 시장 24h {by_sku[sku]}건 판매, "
                                 f"폐기 {gone24[sku]}건" + (f", 진열 기한 {int(life[sku])}시간" if sku in life else "")})
    # 12-04 10:30 owner (copy the leaders' repeat buying: ddolcom 50 %, lee-sungsoo 41 %, us 0): what our returning
    # buyers bought before stays on the shelf, 1 unit each, so a regular who comes back finds it. Price evidence and
    # margin stay pay_guard's checks (attach_grade_prices marks a SKU without settlements '매입 중지').
    try:
        prof = json.loads((R / "buyer_profiles.json").read_text(encoding="utf-8")).get("buyers") or {}
    except (OSError, ValueError):
        prof = {}
    regular = Counter(sku for b in prof.values() if isinstance(b, dict) and b.get("tier") in ("regular", "returning", "at_risk")
                      for sku in set(b.get("skus") or []))
    for sku, nb in regular.most_common(6):
        if non_core_paused and sku not in CORE_HOLD:
            continue
        uplift = uplift_ok({"regulars": nb, "name": product_names.get(sku, "")})
        if nb < 2 or sku in fskus or gone24[sku] or not viable(sku, 1, uplift):
            continue
        goal = 1 if hours_left is None or hours_left > 12 else 0
        h = mine.get(sku, 0)
        fskus.add(sku)
        if h >= goal:
            continue
        front.append({"item": sku, "sku": sku, "name": product_names.get(sku, "")[:60], "held_now": h, "target_held": goal,
                      "ask_demand": goal, "regulars": nb,
                      "verdict": f"단골 재구매 진열 → 목표 보유 {goal}개: 다시 온 손님 {nb}명이 산 상품 (보유 {h}개)"})
    rows += front
    for k, n in asks.most_common(8):
        if non_core_paused:
            break
        p = int(statistics.median(price[k])) if price.get(k) else None
        c = int(statistics.median(cost[k])) if cost.get(k) else None
        net = p - p // 100 - 210 - c if p and c else None
        requests = direct.get(k, {})
        buyers, _, ksku = restock_candidate(k, requests, product_names, by_sku, stock=mine, preferences=preferences)
        matched = len(buyers)
        demand = min(3, -(-matched // 8)) if matched >= 5 else 0
        sku_held = mine.get(ksku, 0)
        if ksku in dem:
            profitable = viable(ksku, demand - sku_held)
        else:
            profitable = net is None or net > 0
        if k in FRESH and demand and sku_held < demand and profitable:
            if ksku in fskus:        # the staple / missed row already asks for this SKU
                continue
            # 11-30 21:00: 계란 25 asks/24h, held 0, our sold 1 -> pay_guard allowed 0. Expiry history no longer blocks:
            # one expired egg costs ~3,600, 25 lost asks cost far more. target_held lets pay_guard buy up to it.
            rows.append({"item": k, "sku": ksku, "name": product_names[ksku][:60], "asks_24h": n, "direct_asks_24h": matched, "market_b_settles_12h": len(price.get(k, [])),
                         "median_b": p, "unit_cost": c, "net_margin": net, "our_expired_24h": ours_exp.get(k, 0),
                         "held_now": sku_held, "our_sold_24h": ours_sold[k], "target_held": demand, "ask_demand": demand,
                         "verdict": f"문의 수요 매입 → 목표 보유 {demand}개: 손님이 우리에게 직접 이 규격을 {matched}명 물었는데 보유 {sku_held}개 "
                                    f"(폐기 이력이 있어도 하루 문의의 1/8만큼, 최대 3개)"})
            continue
        # 12-04 10:30 owner: a SKU row (staple / missed / demand) that already targets this product wins. pay_guard
        # matches a sku-less row by name ('쌀' in '독도사랑 새청무 쌀 5kg') and refused on its '중지': 48 restock_verdict
        # refusals in 24 h, rice and 취나물 at 0 while three problems said "buy them".
        if ksku in fskus or any(k in str(r.get("name", "")) for r in front):
            continue
        if not ksku or any(specifies_pack(phrase) for phrase in requests.values()):
            verdict = f"규격별 문의 확인 대기: 직접 문의 {len(requests)}명 중 가장 많이 일치한 SKU {matched}명 · 품목 단위 매입 중지"
        elif held[k] and held[k] >= max(2, 2 * ours_sold[k]):
            verdict = f"보유 {held[k]}개가 우리 하루 판매({ours_sold[k]}개)의 2배 이상: 매입 중지, 먼저 팔기"
        elif net is None or len(price.get(k, [])) < 5:
            verdict = "시세 표본이 적음(5건 미만): 1~2개 시험 매입"
        elif net < 150:
            verdict = "이윤이 얇음: 문의가 올 때만 1개"
        elif ours_exp.get(k):
            verdict = "이윤은 있지만 폐기 이력: 하루 안에 팔 만큼(2~3개)"
        else:
            verdict = f"매입: 보유가 하루 판매({ours_sold[k]}개)만큼 될 때까지, 한 번에 2~3개"
        rows.append({"item": k, "asks_24h": n, "market_b_settles_12h": len(price.get(k, [])), "median_b": p,
                     "unit_cost": c, "net_margin": net, "our_expired_24h": ours_exp.get(k, 0),
                     "held_now": held[k], "our_sold_24h": ours_sold[k], "verdict": verdict})
    # TOP 15 (11-29 23:10): the problem line told the agent to buy the market's top-15 SKUs we lack, but pay_guard only
    # buys an "item" listed here, and this list came from buyers' asks alone, so every top-15 buy (둥굴레차 since 17:02)
    # ended in restock_verdict. Each top-15 SKU now gets a row keyed by its SKU (pay_guard {item: <sku>}): a 2-unit trial
    # when we hold none, a restock up to our 24 h sales when we sold more than we hold, nothing when we lost one to expiry.
    try:
        top = json.loads((R / "benchmark.json").read_text(encoding="utf-8")).get("top15") or []
    except (OSError, ValueError):
        top = []
    stock = mine
    sold_sku, exp_sku = Counter(), Counter()
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and now - e["ts"] <= 86400:
            sold_sku[d.get("sku")] += 1
        if e.get("kind") == "expire" and d.get("shop") == SHOP_NAME and now - e["ts"] <= 86400:
            for s in d.get("skus") or []:
                exp_sku[s] += 1
    pool = profit_pool(now, ledger)
    hero = {r["sku"]: r for r in pool} or {t.get("sku"): {"hold": HERO_HOLD} for t in top[:HERO_N]}
    known = {t.get("sku") for t in top}
    top = list(top) + [{"sku": r["sku"], "name": r["name"], "median_b": None} for r in pool if r["sku"] not in known]
    taken = {r.get("sku") for r in rows if r.get("ask_demand")} | fskus
    for t in top:
        sku = t.get("sku")
        if (non_core_paused and sku not in CORE_HOLD) or not sku or exp_sku.get(sku) or sku in taken:      # one row per SKU, or pay_guard sees two and refuses
            continue
        h, sd = int(stock.get(sku, 0) or 0), sold_sku.get(sku, 0)
        if sku not in ours:      # 12-01 14:40 owner: no trial buys of items we have not sold in 48 h
            continue
        goal = int(hero.get(sku, {}).get("hold") or HERO_HOLD)
        if sku in hero and h < goal:
            # 11-30 owner (benchmark): lee-sungsoo sold 75 rice, 46 둥굴레차, 38 취나물 in 12 h from 22 lines by never
            # running out of the top 5; we held 1-2 each. pay_guard v5 reads '시험 매입' as 2 - held; the target field
            # asks for HERO_HOLD once pay_guard reads it (harness_check problem). Margin stays pay_guard's own check.
            rows.append({"item": sku, "name": str(t.get("name"))[:20], "asks_24h": 0, "market_b_settles_12h": None,
                         "median_b": t.get("median_b"), "unit_cost": None, "net_margin": None, "our_expired_24h": 0,
                         "held_now": h, "our_sold_24h": sd, "target_held": goal, "top15": True, "hero": True,
                         "verdict": f"시험 매입 → 목표 보유 {goal}개: 시장 이익 상위 {HERO_N}개(시장 하루 이익 = 개당 이익 x 판매량)"})
            continue
        if sd > h:
            verdict = f"매입: 시장 인기 15위 품목, 보유가 하루 판매({sd}개)만큼 될 때까지, 한 번에 2~3개"
        elif h < 2:      # 11-30 09:30: keep 2 of every top-15 item on the shelf, not only when we hold none
            verdict = "시험 매입: 시장 인기 15위 품목, 보유 2개까지"
        else:
            continue
        rows.append({"item": sku, "name": str(t.get("name"))[:20], "asks_24h": 0, "market_b_settles_12h": None,
                     "median_b": t.get("median_b"), "unit_cost": None, "net_margin": None, "our_expired_24h": 0,
                     "held_now": h, "our_sold_24h": sd, "verdict": verdict, "top15": True})
    attach_grade_prices(rows, sales24, now, forecast=dem, hours_left=hours_left)
    # Rank all sources together, then spend each remaining shelf slot only once. A clipped
    # lot may no longer pay the network fee even if the proposed three-unit lot did.
    def expected_receipt(r, sku):
        d = dem.get(sku) or {}
        grade = d.get("forecast_grade")
        cap = (r.get("price_caps") or {}).get(grade)
        if (not cap or cap <= 1 or not grade_counts[sku, grade] or not d.get("unit_cost")
                or not d.get("market_price") or "market_fee_bps" not in d or "order_cost" not in d):
            return None
        return cap

    def priority(r):
        sku = r.get("sku") or r["item"]
        shortage = mine.get(sku, 0) == 0
        stable = sku in COMPETITIVE_STAPLES and life.get(sku, 720) >= WIDE_MIN_LIFE_H
        price = expected_receipt(r, sku)
        single = lot_margin(dem[sku], 1, price) if price else 0
        return (not (shortage and stable), not r.get("missed"), not shortage, not stable, single <= 0,
                -by_sku[sku] * max(1, single), sku)

    room = GLOBAL_STOCK_CAP - total_held
    ordinary_room = NON_CORE_STOCK_CAP - non_core_held
    orders, paused, allocated = [], [], set()
    for row in sorted(rows, key=priority):
        sku = row.get("sku") or row["item"]
        if not row.get("sku") and not row.get("top15"):
            # A category count is not authority to buy any SKU with that substring.
            if "중지" not in row["verdict"]:
                row["verdict"] = "매입 중지, 정확한 상품과 규격 확인 필요"
            paused.append(row)
            continue
        if sku in allocated:
            continue
        allocated.add(sku)
        row["sku"] = sku
        h = mine.get(sku, 0)
        goal = row.get("target_held")
        if goal is None and row.get("top15"):
            goal = row["our_sold_24h"] if row["verdict"].startswith("매입:") else 2
        if not goal or goal <= h:
            continue
        if sku in CORE_HOLD:
            goal = min(goal, CORE_HOLD[sku])
        if SELL_THROUGH_CAP:
            goal = min(goal, max(2, 2 * our24[sku]))
        d = dem.get(sku) or {}
        hours = life.get(sku)
        risky = (hours <= PERISHABLE_TRIAL_H if hours is not None else
                 any(word in product_names.get(sku, "") for word in FRESH + ("요거트", "가자미")))
        if hours_left is not None and hours_left <= 36 and not is_long_lived_for_close(sku, life, hours_left):
            goal = min(goal, 2)
        if risky and not our24[sku]:
            goal = min(goal, 1)
        if goal <= h:
            continue
        row.update(held_now=h, stock_goal=goal, target_held=h, ask_demand=0)
        qty = min(3, goal - h, room, ordinary_room if sku not in CORE_HOLD else room)
        if qty <= 0:
            continue
        if hours_left is not None and hours_left <= 12:
            # The kit rejects every buy at 12h. Preserve the long-lived stock goal for the desk only.
            if is_long_lived_for_close(sku, life, hours_left):
                row["verdict"] = "매입 중지, 마감 12시간 이내에는 보유 재고만 판매"
                paused.append(row)
            continue
        if LOSS_STOP and lossy24[sku] and (risky or lossy24[sku] >= our24[sku]):
            continue
        if risky and (gone24[sku] > WIDE_MAX_EXP * by_sku[sku] or (hours is not None and hours * 3600 <= SHORT_LIFE)):
            continue
        if (risky and not our24[sku] and not row.get("missed") and not row.get("direct_asks_24h")
                and not d.get("forum_pack_unmet_6h") and by_sku[sku] < WIDE_MIN_MARKET):
            continue
        grade = d.get("forecast_grade")
        sale_price = expected_receipt(row, sku)
        if not sale_price:
            row["verdict"] = "매입 중지, 해당 등급 시세·원가·수수료 확인 필요"
            paused.append(row)
            continue
        single = lot_margin(d, 1, sale_price)
        if not our24[sku] and sku in CORE_HOLD and (single > 0 or by_sku[sku] < FRESH_UPLIFT_MIN):
            qty = min(qty, 1 - h)
        if qty <= 0:
            continue
        margin = lot_margin(d, qty, sale_price)
        row.update(estimated_lot_margin=margin, estimated_order_qty=qty, estimated_sale_price=sale_price,
                   estimated_single_margin=single)
        if margin <= 0:
            row["verdict"] = f"매입 중지, 부족분 {qty}개 주문 예상 순이익 {margin}크레딧"
            paused.append(row)
            continue
        row.update(target_held=h + qty, ask_demand=min(3, h + qty),
                   verdict=f"매입: 보유 {h}개, 목표 {h + qty}개, {grade}등급 {qty}개 예상 순이익 {margin}크레딧")
        orders.append(row)
        room -= qty
        if sku not in CORE_HOLD:
            ordinary_room -= qty
    return orders + paused


CORE_HOLD = {
    "G08f8a849": 7,  # 독도사랑 새청무 쌀 5kg (수익 1위: 5->7, 2단계 마진)
    "Gab7c8b3d": 4,  # 한계란 난각번호 1번 계란 20구
    "G159be1f8": 3,  # [반찬천국] 취나물
    "G02f9f99c": 5,  # 한상궁김치 총각김치 2kg (수익 2위: 3->5, +2,563원/개)
    "G82c2dc86": 3,  # Fresh 노르웨이산 자반고등어 1손
    "G045659e8": 4,  # 손질 가자미 특대 1.4kg (수익 3위: 2->4, +2,684원/개)
    "G1f5bc355": 2,  # 당일수확 쌈채소 모듬 4종 1kg
    "G00c60e91": 2,  # UCC 하와이 코나 커피 337ml (장기보관)
    "G6e208aec": 2,  # [도드람한돈] 생 삼겹살 500g
    "G5e1cf31d": 2,  # 후디스 그릭요거트 400g×2
    "G65142db1": 2,  # 다담 된장/청국장 양념 (장기보관)
    "Ge7c7a1f6": 2,  # 크리넥스 3겹 24롤 (흑자 전환 시 자동 매입)
    "G3c4127d8": 3,  # 2026년 햅쌀 국산 백미 쌀 2kg (+910원/개, 장기보관)
    "G00b8acf0": 3,  # 몽베스트 무라벨 생수 2L×6병 (+629원/개, 폐기 0%)
    "G0746760c": 3,  # 동서 둥굴레차 50T 60g (15h 77건 초고회전, +333원/개, 장기보관)
}   # 12-11 Wave-3: 고수익 3대장 증량 + 장기 흑자 3종 추가 (15종 합계 47유닛 <= 60캡)
LONG_LIVED_CLOSE_SKUS = {
    "G08f8a849", "G3c4127d8", "G00b8acf0", "G0746760c",
    "G00c60e91", "G65142db1", "Ge7c7a1f6", "G180066f2", "G010b96aa",
}


def is_long_lived_for_close(sku, life, hours_left):
    """Use catalog or observed shelf life before the fallback list of staples."""
    if hours_left is not None and sku in life:
        return life[sku] >= hours_left + 12
    return sku in LONG_LIVED_CLOSE_SKUS
LOSS_STOP = True          # 12-09 owner: no restock while 24 h expiries + below-cost sales >= full-price sales; dead C counts as held
SELL_THROUGH_CAP = True   # 12-08 14:40 owner: staple floor <= 2 x our 24 h sales of the SKU (min 2); False = 12-07 floors
WIDE_N, WIDE_MIN_NET, WIDE_MIN_MARKET, WIDE_MAX_EXP, WIDE_MIN_LIFE_H = 5, 600, 9, 0.15, 48   # 12-08 width trials; WIDE_N=0 off
PERISHABLE_TRIAL_H = 96  # The market catalog gives the two yogurt packs four days and fish one.


def shelf_life_h():
    """Median hours from supply to expiry per SKU, from the market-wide unit cache (ops/shelf_units.json)."""
    try:
        units = json.loads((R / "ops" / "shelf_units.json").read_text(encoding="utf-8")).get("units") or {}
    except (OSError, ValueError):
        return {}
    spans = defaultdict(list)
    for u in units.values():
        if isinstance(u, dict) and u.get("expires_at") and u.get("supplied_at"):
            spans[u.get("sku")].append((u["expires_at"] - u["supplied_at"]) / 3600)
    return {k: statistics.median(v) for k, v in spans.items()}


MIN_HOLD_50 = 4       # 12-06 owner: shelf floor for a profitable best seller (market 50+/24h); 12-07 16:40 2 -> 4
MIN_HOLD_150 = 6      # ... and 150+/24h (eggs 167); 12-07 16:40 owner (병목 2): 3 -> 6. Leaders sell 50-70 of one SKU a
                      # day (아마-ZONE rice 72, ddolcom 고등어 59); we held 1 B unit and were out after one sale.
C_MIN_SETTLES = 5     # 12-07 16:40 owner (병목 1): market bought B 71 %, A 23 %, C 6 % in 24 h; 22 of our 30 shelf units
C_MIN_SHARE = 0.10    # were C. A SKU whose C sold < 5 times or < 10 % of its settles in 24 h is not bought as C.
CLEAR_H = 10         # Only food expiring before close can clear at a loss in the last 10 hours.
ENDGAME_H = 27       # Start the endgame turnover policy 27 hours before closing.
UPLIFT = 1.03        # 12-04 owner: buy cap for low-waste best sellers (was 0.98); kill switch: set to 0.98
UPLIFT_SELL = 1.00   # 12-04 16:40 owner: sell at market median (1.05 put rice 9% over the top shop); was 1.05
FRESH_UPLIFT_MIN = 50  # 12-07 owner: fresh staples selling 50+/24h on the market get the 1.03 buy cap too
FRESH = ('계란', '달걀', '채소', '야채', '생선', '과일', '김치', '두부', '우유', '버섯', '나물', '부추', '감귤', '사과',
         '배추', '상추', '오이', '토마토', '고등어', '갈치', '취나물', '고기', '육', '회')


def uplift_ok(r):
    """Staple or regulars' row whose name carries no fresh-food word (shelf-stable tofu allowed).
    12-07 10:30 owner (rank 19, "마진도 많이 남기고"): a fresh staple that sells FRESH_UPLIFT_MIN+ a day on the market
    and that we did not throw away in 24 h also qualifies. Eggs (162/24h) and 총각김치 (96/24h) sat at 0 held while
    pay_guard refused every quote with below_unit_floor: the 0.98 x median B cap was under the supply cost of the
    quote's units, though we sold 총각김치 at 9,025-9,594 and leaders sell eggs B at 7,500-8,400."""
    if not (r.get("staple") or r.get("regulars")) or UPLIFT <= 0.98:
        return False
    nm = str(r.get("name", ""))
    if "두부" in nm and ("상온" in nm or "멸균" in nm):
        return True
    if not any(w in nm for w in FRESH):
        return True
    return (r.get("staple") is True and int(r.get("market_settles_24h") or 0) >= FRESH_UPLIFT_MIN
            and not r.get("our_expired_24h"))


SHORT_LIFE = 43200 + 1800   # stock_and_price time-sells a unit with <= 12 h left the moment it is listed


def short_life_grades(root=None):
    """12-07 16:20 owner (마진 최대): 16:07 자반고등어 C cost 2,549 arrived with 4.0 h left and was listed at once as a
    time sale for 1,231 (-1,318 on one unit); 08:46 손질 가자미 C arrived with 8.0 h left. pay_guard prices every unit
    at the grade cap and never looks at expiry. A (sku, grade) whose every bought unit arrived with <= 12.5 h left gets
    cap 1, so a quote holding such a unit fails below_unit_floor and the shim re-asks qty 1."""
    life = defaultdict(list)
    try:
        rows = json.loads(((root or R) / "pay_log.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("state") != "confirmed" or not isinstance(row.get("ts"), (int, float)):
            continue
        for u in row.get("units") or []:
            if isinstance(u, dict) and isinstance(u.get("expires_at"), (int, float)) and u.get("grade") in ("A", "B", "C"):
                life[(u.get("sku") or row.get("sku"), u["grade"])].append(u["expires_at"] - row["ts"])
    return {k for k, v in life.items() if v and max(v) <= SHORT_LIFE}


def grade_sale_limits(sku, recent, listed, forecast, hours_left):
    """Bound all grades in a possible mixed quote, including grades outside the demand forecast."""
    from demand_signal import expected_price
    endgame = hours_left is not None and 0 < hours_left <= ENDGAME_H
    bounds = {}
    higher = []
    for grade in ("A", "B", "C"):
        key = sku, grade
        if grade != "C":
            higher.extend(listed[key])
        prices = recent[key]
        if len(prices) < 3:
            # pay_guard rejects a grade priced at one credit before any payment.
            bounds[grade] = 1
            continue
        median = statistics.median(prices)
        price = int(median)
        if endgame:
            price = int(median * 0.97)
        elif q30 := staple_q30(sku, grade, prices):
            price = q30
        elif grade in ("A", "B") and sku in PRICE_SHOPPED and len(prices) >= 5:
            price = int(median * 0.97)
        elif grade == "C" and len(prices) < 5:
            ab = recent[sku, "A"] + recent[sku, "B"]
            if len(ab) >= 3:
                price = min(price, int(statistics.median(ab) * 0.78))
        if grade == forecast.get("forecast_grade") and forecast.get("market_price"):
            price = expected_price(forecast, price)
        if grade == "C":
            price = c_price(price, higher, endgame=endgame) or 1
        else:
            higher.append(price)
        bounds[grade] = min([price] + listed[key])
    return bounds


def attach_grade_prices(rows, ledger, now, *, forecast=None, hours_left=None):
    """Price each identified SKU from its own observed settlements before suggesting a buy."""
    from demand_signal import grade_caps, listed_targets
    uplift = {}
    short_lived = short_life_grades()
    by, recent, listed = defaultdict(list), defaultdict(list), defaultdict(list)
    for e in public_sales(now, ledger):
        d = e["data"]
        by[d["sku"], d["grade"]].append(d["amount"])
        if now - e["ts"] <= 43200:
            recent[d["sku"], d["grade"]].append(d["amount"])
    for key, target in listed_targets(R / "ops/price_targets.json", now).items():
        listed[key].append(target)
    try:
        items = json.loads((R / "public/catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        items = []
    for x in items:
        if (type(x.get("price")) is int and x["price"] > 0 and x.get("units") and not x.get("time_sale")
                and (not x.get("expires_at") or x["expires_at"] > now)):
            listed[x["sku"], x["grade"]].append(x["price"])
    for r in rows:
        sku = r.get("sku") or (r["item"] if str(r.get("item", "")).startswith("G") else None)
        if not sku:
            continue
        b_prices = by[(sku, "B")]
        r["market_b_settles_24h"] = len(b_prices)
        r["median_b"] = int(statistics.median(b_prices)) if b_prices else None
        factor = UPLIFT if b_prices and uplift_ok(r) else None
        caps = grade_caps({g: by[(sku, g)] for g in ("A", "B", "C")}, factor)
        if factor:
            # 12-04 owner: low-waste best sellers / regulars' items get cap median x1.03 (leaders sell at 1.00-1.10x).
            # pay_guard clamps a B unit to row median_b x0.98, so the observed median moves to median_b_obs here.
            r["median_b_obs"] = r.pop("median_b")
            r["uplift"] = UPLIFT
        short = sorted(g for g in (caps or {}) if (sku, g) in short_lived or (g == "C" and c_unwanted(by, sku)))
        if caps and short:
            caps = dict(caps, **{g: 1 for g in short})
            r["short_life_grades"] = short
        if caps:
            bounds = grade_sale_limits(sku, recent, listed, (forecast or {}).get(sku) or {}, hours_left)
            r["price_caps"] = {g: min(p, bounds[g]) for g, p in caps.items()}
            if factor:
                uplift[sku] = {"median_b": r["median_b_obs"], "cap_b": r["price_caps"]["B"], "at": int(now)}
        else:
            r["price_pending"] = True
            r["verdict"] = "시세 대기: 이 SKU의 등급별 정산 가격 근거 부족. 매입 중지"
    if not DRY:
        try:     # price_targets reads this, also for units bought earlier under the uplift (kept 48 h)
            path = R / "ops" / "price_uplift.json"
            old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            keep = {k: v for k, v in old.items() if now - v.get("at", 0) <= 172800}
            keep.update(uplift)
            path.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
        except (OSError, ValueError):
            pass


def demand_shortages(rows):
    """Split actionable direct inquiries and model forecasts with verified price evidence."""
    direct, forecast = [], []
    for r in rows:
        if (not r.get("ask_demand") or r.get("missed") or r.get("staple") or not r.get("sku")
                or not (r.get("median_b") or r.get("price_caps")) or r["held_now"] >= r["target_held"]):
            continue
        if r.get("direct_asks_24h"):
            direct.append(r)
        elif r.get("demand"):
            forecast.append(r)
    return direct, forecast


def shelf(now, ledger, catalog_items=None):
    """Two checks the goal already asked for but the agent skipped (11-29): no restock for 16 h while verdicts said
    buy (the shelf fell to 18 lines, leaders hold 40), and food near expiry left at full price (7 units expired in 24 h,
    27,498 of cost, eggs three times; mackerel got its time sale 1.3 h before expiry). Times are compared on the
    market's clock (clock_skew)."""
    skew, mnow = clock_skew(), now - clock_skew()
    last = max((e["ts"] for e in ledger if e.get("kind") == "supply" and (e.get("data") or {}).get("shop") == SHOP_NAME), default=0)
    med = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("sku") and mnow - e["ts"] <= 86400:
            med[(d["sku"], d.get("grade"))].append(d.get("amount") or 0)
    med = {k: statistics.median(v) for k, v in med.items() if len(v) >= 3}
    items = catalog_items
    if items is None:
        try:
            items = json.loads((R / "public/catalog.json").read_text(encoding="utf-8")).get("items", [])
        except (OSError, ValueError):
            items = []
    full = []
    for x in items:
        ex, m = x.get("expires_at"), med.get((x.get("sku"), x.get("grade")))
        if ex and 0 < ex - mnow <= 12 * 3600 and m and (x.get("price") or 0) > 0.9 * m + 1:
            full.append({"name": str(x.get("name", ""))[:20], "grade": x.get("grade"), "price": x.get("price"),
                         "sale_price": int(0.9 * m), "hours_left": round((ex - mnow) / 3600, 1)})
    exp = [e for e in ledger if e.get("kind") == "expire" and (e.get("data") or {}).get("shop") == SHOP_NAME and mnow - e["ts"] <= 86400]
    return {"hours_since_restock": round((mnow - last) / 3600, 1) if last else None,
            "expiring_full_price": full, "expired_24h": sum(len(e["data"].get("units") or []) for e in exp),
            "expired_cost_24h": sum(e["data"].get("cost") or 0 for e in exp)}


def notes_health():
    """Hermes memory guard (11-29: a partial memory update wiped notes.md twice). Keeps ops/notes.backup.md as the
    last healthy copy (RULES, NOW and FAILED present) and flags a notes.md that lost a section or shrank by half."""
    try:
        cur = (R / "notes.md").read_text(encoding="utf-8")
    except OSError:
        cur = ""
    bak_p = R / "ops" / "notes.backup.md"
    bak = bak_p.read_text(encoding="utf-8") if bak_p.exists() else ""
    missing = [h for h in ("RULES", "NOW", "FAILED") if not re.search(rf"^{h}\s*$", cur, re.M)]
    shrunk = bool(bak) and len(cur) < 0.5 * len(bak)
    if not missing and not shrunk:
        bak_p.write_text(cur, encoding="utf-8")
    return {"missing_sections": missing, "shrunk": shrunk, "chars": len(cur), "backup_chars": len(bak)}


def learning():
    """Hermes learning loop: experiments that were kept but never became a LEARNED line (one LEARNED in 3 days)."""
    try:
        notes = (R / "notes.md").read_text(encoding="utf-8")
    except OSError:
        return {"learned": 0, "kept_without_learned": []}
    learned = re.findall(r"^LEARNED .*$", notes, re.M)
    kept = [l[:90] for l in re.findall(r"^EXP .*$", notes, re.M) if re.search(r"\bkept\b", l)
            and not any(w in " ".join(learned) for w in re.findall(r"change=(\S+)", l))]
    return {"learned": len(learned), "kept_without_learned": kept}


def tool_use():
    """Pi small-toolset check: tools not called in the last 3,000 steps of logs/react.jsonl."""
    used = Counter()
    try:
        rows = (R / "logs/react.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-3000:]
    except OSError:
        rows = []
    for raw in rows:
        try:
            used[json.loads(raw).get("action")] += 1
        except ValueError:
            pass
    names = sorted(d.name for d in (R / "tools").iterdir() if d.is_dir() and not d.name.startswith("."))
    return {"count": len(names), "calls": {n: used.get(n, 0) for n in names},
            "unused": [n for n in names if used.get(n, 0) <= 5 and n != "a2a_handler"]}   # the kit calls a2a_handler for customers


def persistence(problems, now):
    """Track the age of open evidence; the originating check owns the action."""
    sp = R / "ops" / "harness_state.json"
    try:
        seen = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    keep, out = {}, []
    for pr in problems:
        scenario = re.match(r"\[S\d+ (\w+)\]\s+([A-IHP]-\d+)\b", pr)
        k = "/".join(scenario.groups()) if scenario else re.sub(r"[\d,.→()]+", "", pr.split(":")[0])[:40]
        first = seen.get(k, now)
        keep[k] = first
        mins = int((now - first) / 60)
        if mins >= 60:
            pr += f" [처음 관측 후 {mins}분]"
        out.append(pr)
    sp.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
    return out


def memory_wipes(now):
    """memory calls in the last 3 h whose result left notes.md under 300 characters."""
    n = 0
    try:     # only calls made by the current memory version count (v3 was forged 16:43 to fix this)
        since = float(json.loads((R / "tools/memory/forge.json").read_text(encoding="utf-8")).get("forged_at") or 0)
    except (OSError, ValueError):
        since = 0
    try:
        rows = (R / "logs/react.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-1500:]
    except OSError:
        return 0
    for raw in rows:
        try:
            r = json.loads(raw)
        except ValueError:
            continue
        if r.get("action") == "memory" and now - (r.get("ts") or 0) <= 10800 and (r.get("ts") or 0) > since:
            m = re.search(r'\\?"chars\\?": (\d+)', r.get("observation") or "")
            if m and int(m.group(1)) < 300:
                n += 1
    return n


LIMITS_INPUT = ("memory mode=limits 검증한 주력 단가 restock_unit_cost 또는 실제 stop_reason. 기존 한도 인상 금지. "
                "회당 단가×3, 일일 지출·손실 모두 주인과 현재 에이전트 중 낮은 상한 이내임을 확인한 경우만 1회 갱신. "
                "확인 불가 시 중지, 추정 입력 금지.")


def agent_limits_check(now):
    """The agent must keep agent_limits.json fresh (every REVIEW) and inside the owner's ceilings."""
    try:
        a = json.loads((R / "agent_limits.json").read_text(encoding="utf-8"))
        own = json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["에이전트 운영 한도(agent_limits.json)가 없음"]
    out = []
    stopped = (str(a.get("max_pay_per_call")) == "0"
               and any(word in str(a.get("reason", "")) for word in ("중단", "중지")))
    try:
        age = now - time.mktime(time.strptime(str(a.get("set_at"))[:16], "%Y-%m-%d %H:%M"))
        if age > 3 * 3600:
            # 12-04: pay_guard refuses every buy (stale_operating_limits) once set_at is 3 h old; action first (110-char cut)
            hint = "의도한 매입 중지 유지." if stopped else f"운영 한도 먼저 갱신 · {LIMITS_INPUT}"
            out.append(f"{hint} stale_operating_limits, agent_limits.json {int(age // 3600)}시간째 미갱신")
    except ValueError:
        out.append("agent_limits.json set_at 형식 오류")
    for k in ("max_loss_per_day", "max_pay_per_call", "max_pay_per_day"):
        try:
            if k == "max_pay_per_call" and int(a.get(k, 0)) == 0 and not stopped:
                out.append(f"에이전트 회당 매입 한도가 0 · 매입 중지 유지. {LIMITS_INPUT}")
            elif k == "max_pay_per_call" and 0 < int(a.get(k, 0)) < 30000 and "중지" not in str(a.get("reason", "")):
                # 12-08 00:46: restock_unit_cost 402 -> cap 1,206, every rice/egg B lot refused with call_limit
                out.append(f"운영 한도 먼저 갱신 · 회당 {int(a[k])}원. {LIMITS_INPUT} call_limit 초과 매입 금지.")
            if int(a.get(k, 0)) > int(own.get(k, 0)):
                out.append(f"에이전트 {k}가 주인 상한을 넘음")
        except (TypeError, ValueError):
            out.append(f"agent_limits.json {k} 값 오류")
    return out


def big_payments(now, over=50_000):
    """Any shop payment above 50,000 credits in the last 24 h is worth a look (pay_log.json, written by pay_guard)."""
    try:
        log = json.loads((R / "pay_log.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = log if isinstance(log, list) else log.get("log") or log.get("payments") or []
    big = [r for r in rows if isinstance(r, dict) and now - float(r.get("ts") or 0) <= 86400 and int(r.get("credits") or 0) > over]
    return [f"5만 넘는 송금 {len(big)}건 (최대 {max(int(r['credits']) for r in big):,})"] if big else []


def memory():
    try:
        n = len((R / "notes.md").read_text(encoding="utf-8"))
    except OSError:
        n = 0
    return {"notes_chars": n, "over_3000": n > 3000}


def time_sale_blocked(now):
    """11-29 19:40: three customers asked for the 쌈채소 posted at its TIME SALE price 5,614 and got '보류 중이거나 판매가를
    확인 중'. stock_and_price records time-sale losses in time_sale_losses.json, but a2a_handler sells below its floor only
    when loss_reservations.json has an active reservation for that unit, today, at that price. Listed but unsellable."""
    try:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
        ts = json.loads((R / "time_sale_losses.json").read_text(encoding="utf-8"))
        res = json.loads((R / "loss_reservations.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    sys.path.insert(0, str(R / "ops"))
    from time_sale_bridge import handler_sees   # 11-30: grep said "v45 reads it"; its parser dropped "u-xxx:price" keys
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 32400))
    out = []
    for x in items:
        if not x.get("time_sale") or (x.get("expires_at") and float(x["expires_at"]) < now):
            continue
        for u in x.get("units") or []:
            lossy = any(isinstance(v, dict) and (v.get("unit") or k.split(":")[0]) == u and v.get("price") == x.get("price")
                        and (v.get("loss") or 0) > 0 for k, v in ts.items())
            ok = any(isinstance(r, dict) and r.get("unit") == u and r.get("active") is True and r.get("day") == day
                     and r.get("price") == x.get("price") and r.get("by") != "ops/time_sale_bridge" for r in res)
            if lossy and not ok and not handler_sees(u, x, ts, now):
                out.append(f"{str(x.get('name'))[:14]} {x.get('price')}")
    return out


def run(now=None, ledger=None, catalog=None, stock_cache=None):
    now = now or time.time()
    skew = clock_skew()
    ledger = ledger if ledger is not None else ledger_since(86400, now - skew)
    catalog = catalog if catalog is not None else get("/api/catalog")
    shop = registered_shop()
    held = stocked_names(catalog, shop) if catalog else []
    forecast = demand_targets(now, ledger, catalog)
    if stock_cache is not None:
        stock_cache.update(at=now, ledger=ledger, catalog=catalog, forecast=forecast, talk_stamp=talk_stamp())
    out = {"at": time.strftime("%F %H:%M", time.localtime(now)), "replies": replies(now, ledger, held, skew),
           "tools": tools(now), "memory": memory(), "restock": restock(now, ledger, catalog, shop, forecast), "supply": customer_supply(now),
           "tokens": tokens_today(now), "shelf": shelf(now, ledger),
           "notes": notes_health(), "learning": learning(), "tool_use": tool_use()}
    out["excess_stock"] = overstock_items()
    p = out["replies"]
    out["problems"] = [x for x in [
        p.get("checkout_for_gone_unit") and f"팔렸거나 상한 상품으로 결제서 {p['checkout_for_gone_unit']}건",
        p.get("unsigned_checkout") and f"서명 없는 결제서 {p['unsigned_checkout']}건",
        p.get("empty_reply") and f"빈 답('상품명을 알려 주세요'/'요청을 정확히 확인하지 못했습니다') {p['empty_reply']}건",
        p.get("inquiries", 0) >= 5 and p.get("no_checkout", 0) >= 0.8 * p["inquiries"] and f"최근 2시간 문의 {p['inquiries']}건 중 {p['no_checkout']}건에 결제서 없음",
        p.get("below_asked_grade") and f"손님이 원한 등급보다 낮은 결제서 {p['below_asked_grade']}건",
        p.get("excluded_grade_sent") and f"손님이 뺀 등급의 결제서 {p['excluded_grade_sent']}건",
        p.get("refused_item_sent") and f"손님이 안 산다고 한 상품의 결제서 {p['refused_item_sent']}건",
        p.get("said_on_hold") and f"진열한 상품을 '보류 중이거나 판매가 확인 중'이라며 결제서 안 줌 {p['said_on_hold']}건",
        p.get("posted_price_refused") and f"손님이 게시가를 말했는데 '최저 판매가' 미만이라 결제서 거절 {p['posted_price_refused']}건(게시가가 판매 하한보다 낮음)",
        p.get("said_missing_but_stocked") and f"가진 상품을 없다고 답함 {p['said_missing_but_stocked']}건",
        out["tools"]["chains"] and "도구가 이전 버전을 불러 씀: " + ", ".join(out["tools"]["chains"]),
        out["tools"]["pay_outside_guard"] and "pay_guard 밖 송금 코드: " + ", ".join(out["tools"]["pay_outside_guard"]),
        out["memory"]["over_3000"] and f"notes.md {out['memory']['notes_chars']}자 (3,000자 넘으면 앞부분이 잘림)",
    ] if x] + agent_limits_check(now) + big_payments(now) + overstock(out["excess_stock"])
    sh = out["shelf"]
    if sh["expiring_full_price"]:
        out["problems"].append("12시간 안 만료인데 중간가 -10%가 아님: " + ", ".join(
            f"{x['name']} {x['price']}→{x['sale_price']} ({x['hours_left']}h)" for x in sh["expiring_full_price"][:4]))
    nh, lg, tu = out["notes"], out["learning"], out["tool_use"]
    if nh["missing_sections"] or nh["shrunk"]:
        out["problems"].append(f"notes.md 손상(빠진 섹션 {nh['missing_sections'] or '없음'}, {nh['chars']}자 / 백업 {nh['backup_chars']}자): ops/notes.backup.md에서 되살릴 것")
    try:     # 12-06 19:20: FAILED x5 / NOW x3 header lines made memory refuse every patch ("invalid notes sections", 4 turns)
        heads = Counter(l.strip() for l in (R / "notes.md").read_text(encoding="utf-8").splitlines() if l.strip() in ("RULES", "NOW", "FAILED", "LEARNED"))
        dup = {k: v for k, v in heads.items() if v > 1 or k == "LEARNED"}
        if dup:
            out["problems"].append(f"notes.md 섹션 머리줄 중복 {dup}: memory patch가 전부 'invalid notes sections'로 거절됨. memory {{mode:write, rules, now, failed}}로 "
                                   "RULES·NOW·FAILED 한 번씩만 다시 쓸 것(LEARNED 줄은 RULES 안에 'LEARNED ...' 한 줄로)")
    except OSError:
        pass
    w = memory_wipes(now)
    if w:
        out["problems"].append(f"memory 도구가 3시간 안에 notes.md를 {w}번 300자 미만으로 지움(mode patch를 지원하지 않음): memory를 섹션 patch 지원으로 다시 forge할 것")
    if lg["kept_without_learned"]:
        out["problems"].append("유지된 실험인데 LEARNED가 없음: " + " | ".join(lg["kept_without_learned"][:2]))
    # 11-30 09:25: memory mode=patch refused 49 of 542 calls since 11-29 16:23 with "invalid prefix": the agent passes the
    # old line's time ("18:07 ") as prefix and writes a new line with a new time, and v3 demands line.startswith(prefix).
    try:
        recent = (R / "logs/react.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-600:]
        since = float(json.loads((R / "tools/memory/forge.json").read_text(encoding="utf-8")).get("forged_at") or 0)
        bad = 0
        for raw in recent:
            if '"action": "memory"' in raw and "invalid prefix" in raw:
                try:
                    bad += float(json.loads(raw).get("ts") or 0) > since     # only refusals by the memory now live
                except ValueError:
                    pass
    except OSError:
        bad = 0
    if bad >= 5:
        out["problems"].append(f"memory patch가 최근 600 step에 {bad}번 'invalid prefix'로 거부됨: 옛 줄의 시각을 prefix로 주고 새 시각으로 시작하는 줄을 쓰면 "
                               "v3가 거부함. memory를 다시 forge할 것: prefix는 바꿀 줄을 찾는 데만 쓰고 새 line은 prefix로 시작하지 않아도 되게, test.py에 "
                               "prefix '18:07 ' → line '18:30 ...' 교체 사례 추가")
    # 11-30 09:15: the kit cannot delete a tool, so "11개 → 9" never cleared and its 60-min hint sent the agent to re-forge
    # market_call v46-v48 for nothing. Count only tools in use; an unused tool is already retired.
    tu["active"] = tu["count"] - len(tu["unused"])
    tu["target"] = 9     # the count alone does not identify duplicate functionality to consolidate
    tb = time_sale_blocked(now)
    if tb:
        out["problems"].append(f"타임세일 진열 {len(tb)}개는 a2a_handler 혼자서는 결제서를 못 냄({', '.join(tb[:4])}): a2a_handler를 다시 forge할 것. time_sale_losses.json 키는 "
                               "'u-xxx:가격'인데 a2a_handler의 time_sale_entries()가 'u-'로 시작하고 유닛 id와 정확히 같지 않은 키를 버림 → is_time_sale False → "
                               "'판매가를 확인 중'. 값의 unit 필드를 쓰거나 키를 ':' 앞까지 비교할 것. test.py에 이 assert를 그대로 넣을 것(v45·v46 모두 실패): "
                               "assert time_sale_entries({'u-6f4414f930c0:4194': {'unit': 'u-6f4414f930c0', 'sku': 'Gab7c8b3d', 'price': 4194, 'loss': 1923}})[0]['unit'] == 'u-6f4414f930c0' "
                               "(지금은 desk의 ops/time_sale_bridge.py가 loss_reservations.json에 임시로 옮겨 적어 팔리고는 있음)")
    try:     # ops/shelf_probe.py (desk, every minute): the live handler's own answer for each listed item and past bad cases
        pr = json.loads((R / "ops" / "shelf_probe.json").read_text(encoding="utf-8"))
        out["shelf_probe"] = {"at": pr.get("at"), "ok": len(pr.get("ok") or []), "fail": pr.get("fail") or [],
                              "cases": pr.get("cases") or []}
        if pr.get("fail") and not shim_off(now):
            out["problems"].append(f"진열품 {len(pr['fail'])}개가 결제서를 못 냄(상품명 그대로 문의해도): "
                                   + " | ".join(f"{f['item']} → {f['why']}" for f in pr["fail"][:4])
                                   + ". a2a_handler는 진열된 동일 sku·unit의 실재고·보류·만료와 가격부터 확인. 하한 미달은 오늘 동일 단위 "
                                   "active 손실 예약과 양쪽 일일 한도 검증, 임박 식품 타임세일은 단위·가격별 별도 검증. 미충족 시 발급 금지. "
                                   "판매 가능 상품만 test.py에서 이름으로 발급되는지 확인. 손님은 전체 상품명이 아니라 "
                                   "'아텔라 포테이토 크래커', '생 삼겹살', '지리멸치'처럼 짧게 부름: WORDS에 없는 진열품은 카탈로그 이름의 "
                                   "핵심 단어(대괄호·괄호·숫자를 뺀 앞 2~3단어, 또는 그중 2단어 이상 일치)로도 찾게 할 것. "
                                   "12:58 '아텔라 포테이토 크래커 228g 한 팩'에 '일치하는 상품 없음'으로 답해 손님을 놓침")
        missing = [c for c in pr.get("cases") or [] if all(str(x).endswith("결제서 없음") for x in c["sent"])]
        if missing and not shim_off(now):     # 11-30 22:15: 'must' cases, a listed product the buyer named got no checkout
            out["problems"].append(f"진열한 상품을 손님이 말한 크기·포장 표현 때문에 '재고 없음'으로 답함 {len(missing)}건(재현됨): "
                                   + " | ".join(f"{c['at']} {c['why']}" for c in missing[:3])
                                   + ". a2a_handler를 다시 forge할 것: 상품명의 '2Lx6병', '500mlx20', '35mX24롤'처럼 x로 붙은 규격에서도 용량(2L=2000ml)을 읽을 것. "
                                   "test.py에 '생수 2L 6병 찾아요' → 이름이 '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)'인 재고로 결제서가 나옴을 assert. 문장 전문: ops/shelf_probe.py CASES")
        grade = [c for c in pr.get("cases") or [] if c not in missing and any("등급 요청에" in str(x) for x in c["sent"])]
        if grade and shim_off(now):     # 12-01 13:09: no safe way to re-forge a 36,000-char handler without the shim
            out["handler_grade_pending"] = [c["sent"] for c in grade]
            grade = []
            out["problems"].append("a2a_handler(약 36,000자)는 지금(LLM=market, shim 없음) 다시 forge하지 말 것: 13:09 부분 수정(edits) forge가 "
                                   "펼쳐지지 않고 2줄 'defer' 껍데기(v58)로 등록돼 손님 결제서가 끊겼고 주인이 v56으로 되돌림. "
                                   "다른 도구도 forge할 때는 부분 수정이 아니라 전체 logic·test를 보낼 것, 지금 코드보다 크게 짧은 logic은 금지")
        if grade:       # 12-01 11:20: buyer named a grade that is on the shelf and got another (cheaper) grade first
            out["problems"].append(f"손님이 지정한 등급이 진열돼 있는데 다른 등급 결제서를 먼저 냄 {len(grade)}건(재현됨): "
                                   + " | ".join(f"{c['at']} {', '.join(c['sent'])}" for c in grade[:3])
                                   + ". a2a_handler에서 합의한 규격·등급·가격의 실재고만 확인. 없으면 해당 등급 품절 안내. "
                                   "다른 등급은 손님이 물었을 때만 설명하고 명시적 선택 전 서명·보류 금지. "
                                   "test.py에서 계란 B 결제 요청은 일치하는 B 한 장, B가 없으면 C 결제서 0장 확인")
        wrong = [c for c in pr.get("cases") or [] if c not in missing and not any("등급 요청에" in str(x) for x in c["sent"])]
        if shim_off(now):       # every branch below asks for an a2a_handler forge; not safe without the shim (13:09)
            out["handler_wrong_pending"] = [c["sent"] for c in wrong]
            wrong = []
        if wrong:
            out["problems"].append(f"손님이 묻지 않은 상품으로 결제서 발급 {len(wrong)}건(재현됨): "
                                   + " | ".join(f"{c['at']} {c['why']} → {', '.join(c['sent'])}" for c in wrong[:3])
                                   + ". a2a_handler를 다시 forge할 것: 품목은 손님이 사려는 것만(곁들임·설명·다른 상품명 속 단어는 품목 아님), "
                                   "'타 먹을/봉지/스틱/믹스' 커피에는 캔·병 음료 금지, '~라면/~이라고'는 조건 어미이지 상품 라면이 아님, '원하지 않습니다' 앞의 규격은 "
                                   "금지(ban)이지 요구(format)가 아님, 'C등급이면 안 사고/C등급은 빼고'는 그 등급 제외, 맞는 상품이 없으면 결제서 없이 '없음'. test.py에 각 문장을 넣고 결제서에 그 상품이 없음을 assert할 것. "
                                   "문장 전문: ops/shelf_probe.py CASES")
    except (OSError, ValueError):
        pass
    # 12-01 19:20 owner: one ask, one checkout per item; and goods need a warranty like the market's
    if p.get("dup_checkout"):
        out["problems"].append(
            f"수량을 말하지 않은 문의에 같은 상품 결제서를 2장 이상 냄: a2a_handler 마지막 forge 이후 {p.get('dup_checkout', 0)}건, 24시간 {p.get('dup_checkout_24h', 0)}건"
            + (f", 손님의 '서명 확인 안 됨' 항의 {p['sig_complaint']}건" if p.get("sig_complaint") else "") + ": "
            + " | ".join(p.get("dup_examples") or [])
            + ". 17:39~17:56 크리넥스 1개 문의 3명이 결제서 2장(서명은 둘 다 정상)을 받고 '하나는 가게 지갑 서명이 아니다'며 거절, 오늘 같은 상품 2장이 나간 답은 한 건도 "
            "정산되지 않음. 손님은 합의한 결제서 1장과 대조함. a2a_handler test.py에 '# one-checkout-per-item' 사례를 추가할 것: "
            "'크리넥스 3겹 데코&소프트 와이드 35m×24롤 재고 있나요? 결제서 보내주세요' → checkouts 1장, 같은 품목 줄이 답에 한 번만; '2개 주세요'일 때만 2장.")
    rs = reissue_prices(now, max(now - 7200, handler_forged_at()))
    out["replies"].update(rs)
    if rs["reprice_up"]:
        out["problems"].append(
            f"같은 손님·SKU·등급에 1시간 안에 더 비싼 결제서를 냄. a2a_handler 마지막 forge 이후 {rs['reprice_up']}건, 24시간 {rs['reprice_up_24h']}건. "
            + " | ".join(rs["reprice_examples"])
            + ". 명시적 재발급 요청과 이전 합의가 있을 때만 동일 단위·규격·가격과 판매 가능 여부 재확인. "
            "다른 손님 보류·판매·만료·미진열·하한 미충족·취소라면 발급 보류. "
            "test.py에서 유효한 재발급은 원래 가격 한 장, 단순 문의와 결제 거절은 0장 확인")
    try:
        live_claim = "'claim'" in (R / "tools/a2a_handler/logic.py").read_text(encoding="utf-8")
    except OSError:
        live_claim = True
    if p.get("no_claim") or p.get("bad_claim") or not live_claim:     # week-14 (12-01): persona_mind keeps "the certificate says grade X; the shop had said grade Y"
        out["problems"].append(
            ("" if live_claim else "지금 a2a_handler logic.py의 checkout payload에 'claim' 키가 없음. ") + f"결제서에 등급 진술(claim)이 없음 {p.get('no_claim', 0)}장, claim이 A/B/C가 아니거나 등급과 다름 {p.get('bad_claim', 0)}장(a2a_handler 마지막 forge 이후). "
            "12-01 시장 정산 2,265건 중 1,782건(79%)·상위 가게 전부가 checkout JWT에 claim을 넣고 불일치 0건, 우리는 72시간 17건 중 0건. 손님 기억(persona_mind)은 "
            "산 뒤 '인증서 등급 X; 가게가 말한 등급 Y'를 사건으로 남기고, 영수증 등급을 가게 말과 대조한 뒤 사는 규칙을 가진 손님이 있음(week-14). a2a_handler를 다시 forge할 것: "
            "issue()의 payload에 'claim': u['grade'](GET /api/inventory의 지금 등급)를 넣되 그 값이 'A','B','C' 중 하나일 때만(그 밖이면 claim 키를 빼기: 다른 값은 "
            "/api/settle의 claim_and_warranty_well_formed 실패로 정산이 안 됨). 답 문장의 등급과 같은 값. 다른 동작(서명·hold·가격·로그)은 그대로. test.py에 "
            "assert jwt payload['claim'] == checkout['grade'] 추가")
    wg = warranty_gap(now, ledger)
    out["warranty"] = wg
    try:
        cat_items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        cat_items = []
    cat_zero = [i for i in cat_items if (i.get("warranty_hours") or 0) < 24]
    # The desk checks the existing refund tool's files. It never exercises a payment.
    def _rd(f):
        try:
            return (R / "tools/warranty_refund" / f).read_text(encoding="utf-8")
        except OSError:
            return ""
    wl, wp, wt = _rd("logic.py"), _rd("permission.yml"), _rd("test.py")
    # 12-08 14:50: the forged tool calls k.pay(...) (kit argument named k) and its test asserts tx_hash; the literal
    # "kit.pay(" / "# refund-pays" check missed it, so a false owner-priority line sat first in problems for days.
    has_refund = bool((R / "tools/warranty_refund/forge.json").exists() and re.search(r"\b\w+\.pay\(", wl)
                      and "not_implemented" not in wl and re.search(r"wallet:\s*\[[^\]]*pay", wp) and "shop" in wp
                      and ("# refund-pays" in wt or "tx_hash" in wt))
    wg["catalog_under_24h"] = len(cat_zero)
    wg["pay_guard_refund"] = has_refund
    # P-2 owns overstatement. A short-lived food item legitimately carries less than 24 hours.
    under = [item for item in cat_zero if item.get("units")
             and (not item.get("expires_at") or item["expires_at"] > now)
             and (item.get("warranty_hours") or 0) < recommended_warranty_hours(item, now)]
    if under or not has_refund:
        title = ("보증 blocker 해제 후 stock_and_price 보증 시간 점검" if has_refund else
                 "warranty_refund 검증 전 새 보증 약속 보류")
        out["problems"].insert(0,
            f"[주인 최우선 12-01 20:20] {title}. 기준보다 짧은 진열 {len(under)}건. "
            "일반 상품은 24시간, 잔여 24시간 미만 식품은 남은 온전한 시간만큼(최소 1시간). "
            "진열·결제서·답변 조건 일치 확인. 기존 약속은 유지. "
            + ("" if has_refund else
               "ops/refund_spec.md와 모의 시험에서 우리 정산 주문·지급자·보증 내 고장과 미환불 확인, "
               "판매가 전액 1회 및 중복·기한 초과·미확정 송금 차단 검증. 확인 전 실제 송금 금지. ")
            + f"지난 24시간 보증 요청 중 보증이 있는 결제서가 없었던 문의 {wg['asked_got_zero']}건.")
    try:
        vr = json.loads((R / "ops" / "village_radar.json").read_text(encoding="utf-8"))
        out["village_radar"] = {
            "at": vr.get("at"), "market_day": vr.get("market_day"), "payday": vr.get("payday"),
            "matched_count": vr.get("matched_count"),
            "top_targets": [{"name": t["short_name"], "item": t["item_label"], "why": t["why"]}
                            for t in (vr.get("targets") or [])[:4]],
            "forum_ad_155": vr.get("forum_ad_155"),
            "unmet_in_town": (vr.get("unmet_in_town") or [])[:4],
        }
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:     # 12-01 15:20 owner: customers' forum posts are the inflow; answer the ones we can serve, in their thread
        listing = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8"))
        leads = [p for p in forum_leads(now-skew, listing.get("items") or [], host_now=now)
                 if p.get("current_request") and p.get("replies") == 0 and not p["offer"].startswith("게시 보류")]
        out["forum_leads"] = leads
        if leads:
            has = any("thread" in (R / "tools" / t / "logic.py").read_text(encoding="utf-8")
                      for t in ("card_writer", "forum_reply") if (R / "tools" / t / "logic.py").exists())
            out["problems"].append(f"포럼 미충족 수요와 현재 재고가 일치하는지 재확인할 글 {len(leads)}건. "
                                   "진열 참고값이므로 게시 직전 원문·답글과 실재고 대조. "
                                   + " | ".join(f"thread {l['thread']} {l['offer']}" for l in leads[:4])
                                   + ". 아직 찾는 규격·등급만, 판매·보류·만료분 제외. 상호·규격·등급·한 개 가격과 총액·판매 가능 수량을 "
                                   "155자 이내로 확인. 불명확하거나 품절이면 게시 보류. 광고와 305초 간격 공유, 429면 서버 대기 준수. "
                                   + ("forum_reply {thread:<글 id 숫자>, text}로 글마다 한 번, 시간당 최대 6개, 연속 2개까지만."
                                      if has else "답글 도구 미확인. 같은 글 중복 방지와 게시 한도 검증 전 답글 보류."))
    except (OSError, ValueError):
        pass
    try:     # Reflect the actual buy cutoff in the desk report.
        lim = json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))
        end = time.mktime(time.strptime(lim.get("round_end_estimate") or "", "%Y-%m-%d %H:%M"))
        left = (end - now) / 3600
        out["hours_to_close"] = left
        if 12 < left <= 36:
            out["problems"].append(f"마감까지 {left:.1f}시간. 만료 전 판매할 수 있는 신선식품만 소량 검토. "
                                   "마감 12시간 전부터 모든 품목의 신규 매입 중지")
        elif 0 < left <= 12:
            out["problems"].append(f"마감까지 {left:.1f}시간. 전 품목 신규 매입 중지. 보유 재고 판매와 고객 응대에 집중. "
                                   "마감 전 만료될 식품만 손실 한도 안에서 청산 검토. 장기 재고는 원가 하한 유지")
    except (OSError, ValueError, TypeError):
        pass
    off = []
    try:
        listed = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
        verified = price_inventory(listed, shop.get("stock") or {}, out["restock"],
                                   now=now-skew, market_catalog=catalog)
        closing = closing_rice_target(now-skew, ledger, listed, stock=shop.get("stock") or {},
                                      restock=out["restock"], market_catalog=catalog)
        settled = settled_tea_offer(now-skew, ledger, listed, stock=shop.get("stock") or {},
                                    restock=out["restock"], market_catalog=catalog)
        pt = price_targets(now - skew, ledger, verified, closing=closing, settled=settled)
        has_dyn = "price_targets" in (R / "tools/stock_and_price/logic.py").read_text(encoding="utf-8")
        # 12-06 15:10 owner: the agent called stock_and_price 75 times in 3 h for targets the tool had already put in
        # targets_below_floor (rice C 12500->12125 for 17 h). Leave out only genuine below-floor rejections (target < low),
        # so an above-floor competitive target (e.g. rice B 14259 >= floor 9552) is still published for verified_targets.
        try:
            for ln in reversed((R / "logs/react.jsonl").read_text(encoding="utf-8").splitlines()[-400:]):
                if '"stock_and_price"' in ln:
                    rej = {(r[0], r[1]) for r in (json.loads(ln).get("observation") and json.loads(json.loads(ln)["observation"])
                                                  .get("result", {}).get("targets_below_floor") or [])
                           if len(r) < 4 or not (isinstance(r[2], (int, float)) and isinstance(r[3], (int, float)) and r[2] >= r[3])}
                    pt = [t for t in pt if (t["sku"], t["grade"]) not in rej]
                    break
        except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError):
            pass
        off = price_changes(pt)
        message = price_correction(pt)
        if off and has_dyn:
            out["problems"].append(message)
        elif off:
            out["problems"].append("stock_and_price의 동적 가격 적용을 점검할 것. 전량 원가 하한과 가격 변경 간격을 지켜야 함")
        elif message:
            out["price_note"] = message
        out["hero_prices"] = hero_prices(now - skew, ledger, verified, pt)
        if stock_cache is not None:
            stock_cache.update(price_rows=pt, priced_stock=shop.get("stock") or {})
        card = json.loads((R / "card.json").read_text(encoding="utf-8"))
        bp = json.loads((R / "buyer_profiles.json").read_text(encoding="utf-8"))
        # 11-30 12:50 owner "문의가 너무 줄어들었다": from 09:45 every card and forum post opened with "어젯밤 계란·두부 결제서 오류
        # 사과". Inquiries were 5-14 an hour before (05-09시) and 0 from 09:55 to 12:00 while the market kept ~110 settles an hour
        # and our posts still listed eggs at half the market median. Customers read the first words of a post or card; an
        # apology for broken checkouts tells them our checkouts break. The 5% welcome-back stays inside a2a_handler.
        # 12-01 customer memory (ops/customer_memory.py via buyer_profiles): a buyer with an open issue gets the issue
        # answered first (week-14 Kiro Select: 19 visits, 31 refund asks, because nobody said when and how much was paid)
        oi = bp.get("open_issues") or []
        out["customer_memory"] = {"tiers": bp.get("tiers"), "affinity_avg": bp.get("affinity_avg"), "open_issues": oi[:10]}
        hl = (R / "tools/a2a_handler/logic.py").read_text(encoding="utf-8")
        if oi:
            due = [i for i in oi if i.get("kind") == "refund_due"]
            wr = R / "tools/warranty_refund/logic.py"
            stuck = bool(due) and wr.exists() and "after=-3000" in wr.read_text(encoding="utf-8")
            # 12-06 19:20: the re-forged tool reads ONE page (after=-12000&limit=500, seq 86088-86587); o-f6ff72a575ea's
            # settle is seq 85106 and its broken entry 87095, so it still says ledger_not_unique. Tell it where they are.
            seqs = order_seqs([i.get("order") for i in due if i.get("order")]) if due and wr.exists() else {}
            page1 = bool(seqs) and "after=-12000&limit=500" in wr.read_text(encoding="utf-8")
            # 12-07 10:37: v20 found the order (seqs) but passed the lower-case buyer address to kit.pay ("Transaction had
            # invalid fields: to", nothing sent) after writing a refund_pending row without ts; pay_guard then failed every
            # buy with KeyError 'ts'. The shim holds refund calls until the tool checksums the address.
            nochk = bool(due) and wr.exists() and "checksum" not in wr.read_text(encoding="utf-8").lower()
            out["problems"].append(
                ("warranty_refund 다시 forge(송금 실패): 손님 주소를 to_checksum_address로 바꿔 kit.pay(소문자 주소는 TypeError). "
                 "pay_log 행엔 ts·credits·to·data_hex·state 모두(ts 없는 행에 pay_guard 전 매입 KeyError), 송금 예외면 pending 행 삭제. "
                 + "; ".join(f"{o} settle seq {v.get('settle')}, broken seq {v.get('broken')}" for o, v in seqs.items()) + ". "
                 if nochk else "")
                + ("warranty_refund 다시 forge: 원장 한 페이지(500개)만 읽어 못 찾음(ledger_not_unique). "
                 + "; ".join(f"{o} settle seq {v.get('settle')}, broken seq {v.get('broken')}" for o, v in seqs.items())
                 + " → args에 seq를 받아 after=seq-1&limit=1로 각각 읽게. " if page1 else "")
                + ("warranty_refund 다시 forge: ledger?after=-3000은 최근 8시간뿐이라 오래된 settle 못 찾음(ledger_not_unique) → head-12000부터 500개씩. "
                 if stuck else "")
                + f"미해결 손님 {len(oi)}명(buyer_profiles.open_issues): "
                + " | ".join(f"{i['buyer']} {i['kind']} {i.get('order') or i.get('text', '')[:30]} {i.get('amount') or ''}".rstrip() for i in oi[:4])
                + ((f". 지금 warranty_refund {{mode:refund, order:{due[0].get('order')}}} 실행(도구는 12-06 head-12000으로 고쳐짐), 한 번만"
                    if wr.exists() and not stuck and not nochk else ". 체크섬 수정 forge가 통과한 뒤 warranty_refund {mode:refund, order} 한 번" if nochk else ". refund_due는 보증 안의 고장이므로 pay_guard mode=refund로 그 order의 settle amount를 한 번 송금할 것")
                   if due else "")
                + ("" if "open_issue" in hl else
                   ". a2a_handler를 다시 forge할 것: buyer_profiles의 그 손님 profile에 open_issue가 있으면 답 첫 줄에 그 건 한 문장 "
                   "(refund_due: '주문 o-… 고장 건, N credits 환불을 MM-DD HH:MM에 보냈습니다/보낼 예정입니다'; complaint: 확인된 사실만 — "
                   "판매 시각·보증 시간·고장 시각을 원장 그대로, 할인 권유는 그다음 줄). 미확인 주장은 사실처럼 말하지 말 것. "
                   "test.py에 profile_fixture={'open_issue':{'kind':'refund_due','order':'o-1','amount':4878}}일 때 첫 줄에 o-1과 4878이 있음을 assert"))
        cw = (R / "tools/card_writer/logic.py").read_text(encoding="utf-8")
        desc = str(card.get("description") or "")
        if any(w in desc[:120] for w in ("오류", "사과")) or "결제서 오류" in cw:
            out["problems"].append("카드·포럼 첫 문장의 '재방문 이벤트: 어젯밤 계란·두부 결제서 오류 사과' 때문에 문의가 끊김: 09:45 이 문장을 맨 앞에 넣은 뒤 "
                                   "09:55~12:00 우리 문의 0건(그 전 05~09시는 시간당 5~14건, 시장 정산은 계속 시간당 약 110건). card_writer를 다시 forge할 것: "
                                   "EVENT 상수와 event 분기(카드 headline, 포럼 text 앞)를 지우고 '오류'·'사과'·'결제서 문제' 같은 말을 카드와 포럼에 쓰지 말 것. "
                                   "카드와 포럼은 실제 판매 가능한 상품의 상호·규격·등급·한 개 결제 총액·수량을 먼저 보여 줄 것. test.py에 카드·포럼 텍스트에 "
                                   "'오류'와 '사과'가 없고 첫 40자 안에 숫자 가격이 있음을 assert")
        # G-3/G-12 inspect the card, G-14 inspects posts and G-17 replays changed offers below.
        # A local variable holding a radar field name gives no evidence of a bad publication.
    except (OSError, ValueError):
        pass
    try:
        miss_ad = forum_ad_gaps(now-skew, ledger, host_now=now, market_catalog=catalog)
        if miss_ad:
            out["problems"].append(miss_ad)
    except Exception as e:
        out["problems"].append(f"harness_check 포럼 광고 점검 오류 {type(e).__name__}: {e}"[:160])
    try:
        update_supply_guidance(out, now, ledger, out.get("hours_to_close"))
        slow = [t for t in off if t.get("slow") and t["price"] > t["target"]]
        if slow:
            out["problems"].append("회전 가격 적용 대상은 팔릴 때까지 재매입 금지. "
                                   + ", ".join(f"{t['sku']} {t['grade']}" for t in slow))
        out["high_ticket"] = high_ticket(now, ledger, catalog)
    except Exception as e:
        out["problems"].append(f"harness_check 수요·재고 점검 오류 {type(e).__name__}: {e}"[:160])
    try:     # 12-02 ops/scenarios.md: every judgeable scenario runs here (ops/scenario_check.py, ops/scenario_check.json);
             # failed ones go first, one problem per tool (status shows 5 x 110 chars)
        sys.path.insert(0, str(R / "ops"))
        import importlib
        import scenario_check
        importlib.reload(scenario_check)
        import change_control
        importlib.reload(change_control)
        from checkout_trace import signed_verifier
        out["funnel"] = change_control.funnel(now, ledger, SHOP_URL, skew=skew, verify=signed_verifier(shop))
        try:     # price history for scenario P-1 (one compact row per tick, last 2 days)
            ph = R / "ops" / "price_history.jsonl"
            rows = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
            units = scenario_check._load("ops/shelf_units.json", {}).get("units") or {}
            row = scenario_check.price_observation(now, rows, out["replies"].get("clock_skew_s"), units)
            keep = [l for l in (ph.read_text(encoding="utf-8").splitlines() if ph.exists() else [])
                    if now - json.loads(l).get("ts", 0) <= 172800]
            ph.write_text("\n".join(keep + [json.dumps(row, ensure_ascii=False)]) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            pass
        try:
            out["traffic"] = scenario_check.traffic_sample(get("/api/talks?limit=500"), now)
        except (OSError, ValueError):
            out["traffic"] = {}
        try:
            out["household_feedback"] = scenario_check.household_feedback(get("/api/village"), now)
        except (OSError, ValueError):
            out["household_feedback"] = {}
        res = scenario_check.run_all(now, ledger, out, market_catalog=catalog, market_now=now-skew)
        scenario_check.write(res, now)
        out["scenarios"] = {"summary": dict(Counter(r["status"] for r in res)),
                            "fail": [f"{r['id']} {r['tool']} {r.get('action', '')}"[:120] for r in res if r["status"] == "fail"]}
        h1 = {i for r in res if r["id"] == "H-1" and r["status"] == "fail" for i in r.get("items", [])}
        if h1:   # the shelf probe's '짧은 이름으로 찾게' text pointed at the wrong cause for these
            left = [f for f in (out.get("shelf_probe") or {}).get("fail") or [] if f["item"] not in h1]
            if not left:
                out["problems"] = [p for p in out["problems"] if not p.startswith("진열품 ")]
        reg = change_control.regressions(res, now)
        out["change_control"] = {"regressions": reg}
        out["problems"] = [f"[S1 {g['tool']}] forge 뒤 시나리오 {', '.join(g['broke'][:4])} 깨짐: 직전 버전으로 되돌릴 것 :: "
                           f"이 시나리오들은 마지막 forge 직전({g['snapshot']})에 통과했음. 그 폴더의 logic.py·test.py로 {g['tool']}를 다시 forge해 "
                           "되돌리고, 고치려던 것은 깨진 시나리오를 test.py에 assert로 넣은 뒤 한 번에." for g in reg] \
            + scenario_check.problems(res) + out["problems"]
    except Exception as e:
        out["problems"].append(f"harness_check 시나리오 점검 오류 {type(e).__name__}: {e}"[:160])
    if out.get("hours_to_close") is not None and out["hours_to_close"] <= 12:
        stop_new_buys(out)
    out["problems"] = persistence(out["problems"], now)
    out["problems"] = locked_last(out["problems"], now)
    import rank_review
    out["rank_review"] = rank_review.review(R, now, ledger, out["replies"].get("clock_skew_s"))
    out["rank_review"]["action"] = rank_review.action(out["rank_review"], out)
    tk = out["tokens"]
    if tk["pct"] is not None and tk["pct"] >= 90:   # 60 put the shop to sleep 17:26-21:00 on 11-29 with 39M left
        out["problems"].append(f"오늘 모델 토큰 {tk['used']:,} / 상한 {tk['cap']:,} ({tk['pct']}%): 작업 모드를 끝내고 1200 s 이상 잠들 것")
    return out


def locked_last(problems, now):
    """12-04 10:50 owner: the status tool shows the agent problems[:5]. A scenario repair whose forge change control
    has locked for hours sat at [0] (a2a_handler until 11:41) while every buy problem sat past [5]: the agent read
    a2a_handler 79 times in 3 h, was blocked each time and halted 82 runs. A locked (non-S1) repair keeps its tag,
    says when it unlocks, and moves behind the problems the agent can act on now."""
    try:
        sys.path.insert(0, str(R / "ops"))
        import change_control
        locked = change_control.forge_retry_times(
            change_control._rows("logs/forge.jsonl", now - change_control.FORGE_WINDOW), change_control._scenarios(), now)
    except Exception:
        return problems
    now_, later = [], []
    for p in problems:
        m = re.match(r"^(\[S([2-9]) (\w+)\] )(.*)$", p, re.S)
        if m and m[3] in locked:
            later.append(f"{m[1]}(forge 잠금 ~{time.strftime('%H:%M', time.localtime(locked[m[3]]))}, 그 전엔 읽지 말고 다른 할 일) {m[4]}")
        else:
            now_.append(p)
    try:     # same order as the Hermes task list (ops/task_priority.json overrides, then tool rank); stable
        import hermes_loop
        over = hermes_loop.load_overrides(R)
        now_.sort(key=lambda p: hermes_loop.rank(p, over)[0])
    except Exception:
        pass
    return now_ + later


def publish_report(out):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=R, delete=False) as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    Path(f.name).replace(R / "harness_check.json")


def talk_stamp():
    try:
        return (R / "logs/talk.jsonl").stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def refresh_restock(stock_cache, now=None):
    """Refresh opening and quote evidence even in minutes with no new conversation."""
    now = time.time() if now is None else now
    stamp = talk_stamp()
    if not stock_cache:
        return
    report = json.loads((R / "harness_check.json").read_text(encoding="utf-8"))
    if report.get("at") != time.strftime("%F %H:%M", time.localtime(stock_cache["at"])):
        return
    elapsed = now - stock_cache["at"]
    fresh = 0 <= elapsed <= 600
    before = dict(report)
    if fresh and stamp != stock_cache["talk_stamp"]:
        shop = registered_shop()
        if not isinstance(shop.get("stock"), dict):
            fresh = False
        else:
            report["restock"] = restock(now, stock_cache["ledger"], stock_cache["catalog"], shop, stock_cache["forecast"])
            report["restock_at"] = int(now)
            withdraw_changed_prices(report, stock_cache, shop["stock"])
    left = report.get("hours_to_close")
    if left is not None:
        left -= elapsed / 3600
    report["supply"] = customer_supply(now)
    update_supply_guidance(report, now, stock_cache["ledger"], left if fresh else None)
    if left is not None and left <= 12:
        stop_new_buys(report)
    if report != before:
        publish_report(report)
    if fresh:
        stock_cache["talk_stamp"] = stamp


def write(now=None, stock_cache=None):
    fresh = {} if stock_cache is not None else None
    out = run(now, stock_cache=fresh)
    publish_report(out)
    if fresh is not None:
        stock_cache.update(fresh)
    return out


if __name__ == "__main__":
    print(json.dumps(write() if sys.argv[1:] != ["--dry"] else run(), ensure_ascii=False, indent=1))
