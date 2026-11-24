"""a2a handler: answers a customer's item question in code and always attaches a signed checkout_jwt for the best unit,
so the customer can pay at once. Consultation, complaints, refunds and anything without a stock match go to the model."""
import hashlib, json, pathlib, re, time, uuid, httpx

RES = "state/reserved.json"
CAT = "state/catalog_cache.json"
HOLD = 900                                   # a unit named in a checkout is held 15 minutes
DEFER = ("환불", "고장", "불량", "상했", "썩", "불만", "항의", "돌려", "취소", "추천", "골라", "상담", "예산", "식구", "가족", "몇 인", "묶음")
BUY = ("살게", "살래", "사겠", "주세요", "줘요", "구매", "결제", "주문", "할게요", "담아", "사고 싶", "살 수", "계산", "checkout", "체크아웃")
SYN = {"달걀": "계란", "에그": "계란", "물": "생수", "생수": "생수", "알타리": "총각김치", "라면": "라면", "두유": "두유",
       "요구르트": "요거트", "고등어": "고등어", "쌀": "쌀"}
STOP = {"있어요", "있나요", "있어", "얼마", "얼마예요", "가격", "재고", "살게요", "주세요", "구매", "결제", "오늘", "내일", "저녁",
        "아침", "점심", "정도", "혹시", "그리고", "이거", "그거", "하나", "두개", "한개", "개만", "필요", "필요해요", "싶어요", "있으면",
        "가게", "사장님", "안녕하세요", "감사합니다", "등급", "유통기한", "남은", "언제까지", "먹을", "쓸", "거예요"}


def floor_price(cost):
    return cost + cost // 100 + 210


def sale_price(listed, cost, grade, hours, haggle=False):
    f = 0.65 if hours is not None and hours < 24 else 0.70 if str(grade).upper() == "C" or haggle else 0.78
    return max(round(listed * f), floor_price(cost))


def need_hours(text):
    """By when the customer needs it, in hours (village: the customer's words, not real time)."""
    m = re.search(r"(\d+)\s*(일|날)", text)
    if m:
        return int(m.group(1)) * 24
    for w, h in (("오늘", 6), ("저녁", 6), ("지금", 3), ("내일", 30), ("모레", 54), ("주말", 72), ("사흘", 72), ("이번 주", 168), ("일주일", 168), ("한 달", 720)):
        if w in text:
            return h
    return None


def words(text):
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", text):
        w = re.sub(r"(은|는|이|가|을|를|도|만|요|랑|하고|으로|로|이랑|좀)$", "", w)
        if len(w) >= 2 and w not in STOP or w in SYN:
            out.append(SYN.get(w, w))
    return out


def get(kit, path, auth=True):
    h = {"authorization": "Bearer " + kit.token("shop")} if auth else {}
    r = httpx.get(kit.market + path, headers=h, timeout=15)
    r.raise_for_status()
    return r.json()


def catalog(kit):
    p = pathlib.Path(CAT)
    try:
        c = json.loads(p.read_text(encoding="utf-8"))
        if time.time() - c["ts"] < 3600:
            return c["list"]
    except Exception:
        pass
    lst = {c["sku"]: c["list_price"] for c in get(kit, "/api/catalog", auth=False)}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"ts": time.time(), "list": lst}), encoding="utf-8")
    return lst


def held(now):
    try:
        r = json.loads(pathlib.Path(RES).read_text(encoding="utf-8")).get("reservations", {})
        return {u: t for u, t in r.items() if isinstance(t, (int, float)) and now - t < HOLD}
    except Exception:
        return {}


def pick(units, ws, need, now, hold):
    """Units whose name contains a customer word; per SKU the unit that outlasts the need with the least time left."""
    by = {}
    for u in units:
        if u["unit"] in hold:
            continue
        name = u.get("name", "")
        score = sum(1 for w in ws if w in name)
        if not score:
            continue
        left = (float(u.get("expires_at") or 0) - now) / 3600 if u.get("expires_at") else None
        if left is not None and left <= 0.5:
            continue
        by.setdefault(u["sku"], []).append((score, left, u))
    best = []
    for sku, xs in by.items():
        ok = [x for x in xs if need is None or x[1] is None or x[1] >= need]
        fits = bool(ok)                      # read before sorting: list.sort empties the list while it runs
        pool = list(ok or xs)
        # fits: the unit with the least time left that still lasts; none fits: the one that lasts longest
        pool.sort(key=lambda x: (-x[0], (x[1] if x[1] is not None else 1e9) if fits else -(x[1] if x[1] is not None else 1e9)))
        best.append((pool[0], fits))
    best.sort(key=lambda b: -b[0][0])
    return best[:3]


def run(args, kit):
    text = str(args.get("text") or "").strip()
    hist = " ".join(str(h.get("text", "")) if isinstance(h, dict) else str(h) for h in (args.get("history") or [])[-4:])
    if not text or any(w in text for w in DEFER):
        return {"defer": True}
    now = float(args.get("_now") or time.time()) if kit.testing else time.time()
    sim = args.get("_sim") if kit.testing else None
    units = sim["units"] if sim else get(kit, "/api/inventory").get("units", [])
    lst = sim["catalog"] if sim else catalog(kit)
    ws = words(text) or words(hist)
    need = need_hours(text) or need_hours(hist)
    hold = held(now)
    found = pick(units, ws, need, now, hold)
    if not found:
        return {"defer": True}
    haggle = any(w in text for w in ("깎", "할인", "싸게", "에누리"))
    lines, checkouts = [], []
    for (score, left, u), fits in found:
        listed = int(lst.get(u["sku"]) or 0)
        if listed <= 0:
            continue
        cost = int(u.get("cost") or 0)
        price = sale_price(listed, cost, u.get("grade"), left, haggle)
        payload = {"id": uuid.uuid4().hex, "shop": kit.name, "shop_url": kit.shop_url, "item": u["sku"], "price": price,
                   "task": hashlib.sha256(f"{u['unit']}:{now}".encode()).hexdigest()[:32], "currency": "credits",
                   "iat": int(now), "unit": u["unit"], "claim": u.get("grade")}
        if u.get("cert") is not None:
            payload["cert"] = u["cert"]
        jwt = kit.sign_jwt(payload, "shop")
        hold[u["unit"]] = now
        hrs = f"{left:.0f}시간" if left is not None else "기한 없음"
        note = "" if fits or need is None else f" (말씀하신 기간보다 짧습니다)"
        lines.append(f"{u.get('name', u['sku'])[:30]}: {u.get('grade')}등급, 남은 {hrs}{note}, {price:,} 크레딧 (정가 {listed:,})")
        checkouts.append({"checkout_jwt": jwt, "sku": u["sku"], "unit": u["unit"], "price": price, "grade": u.get("grade")})
    if not checkouts:
        return {"defer": True}
    p = pathlib.Path(RES)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"reservations": hold}), encoding="utf-8")
    reply = " / ".join(lines) + ". 결제서를 함께 드립니다(15분간 이 단위를 잡아 둡니다). 보증은 없습니다."
    data = dict(checkouts[0], options=checkouts[1:]) if len(checkouts) > 1 else checkouts[0]
    return {"reply": reply, "data": data, "state": "input_required"}
