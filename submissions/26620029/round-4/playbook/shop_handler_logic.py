import hashlib, json, pathlib, re, time, uuid, httpx
RES, CAT, HOLD = "state/reserved.json", "state/catalog_cache.json", 180   # 12-07 07:50: 138 paid checkouts in 6 h all paid within 180 s (135 within 120 s) while 44% never paid and held stock 5 min; buyers posted "결제 중이라 못 샀다"   # 900 until 11-26 02:55: 9 of 10 checkouts went unpaid and held the stock, a customer was told we had no eggs while we held 5
DEFER = ("환불", "고장", "불량", "상했", "썩", "불만", "항의", "돌려", "취소")
SYN = {"상추": "쌈채소", "깻잎": "쌈채소", "파스타": "스파게티", "파스타면": "스파게티", "스파게티면": "스파게티", "고기": "삼겹살", "생고기": "삼겹살", "돼지고기": "삼겹살", "티슈": "크리넥스", "휴지": "크리넥스", "화장지": "크리넥스", "두루마리": "크리넥스", "달걀": "계란", "에그": "계란", "물": "생수", "알타리": "총각김치", "요구르트": "요거트", "쌀": "쌀", "빵": "빵", "떡": "떡", "귤": "감귤", "밥": "밥", "차": "차", "콩": "콩", "김": "김"}   # one-syllable foods
STOP = set("있어요 있나요 있어 얼마 얼마예요 가격 재고 살게요 주세요 구매 결제 오늘 내일 저녁 아침 점심 정도 혹시 그리고 하나 필요 필요해요 있으면 사장님 안녕하세요 감사합니다 등급 유통기한 남은 언제까지 먹을 거예요".split())

def sale_price(listed, cost, grade, hours, haggle=False):
    # an expired unit is a total loss: in the last 12 h sell below cost to take part of it back
    # (11-26 04:55: over 6 h the gross profit was 20,035 and expiry cost 35,836)
    if hours is not None and hours < 6:          # 11-26 13:25 user: under 6 h, take even 30% of cost rather than throw it away
        return max(round(cost * 0.3), 300)
    if hours is not None and hours < 12:
        return max(round(listed * 0.50), round(cost * 0.8))
    # 11-26 02:25: the market sold A/B at a median 0.66-0.70 of list over 3 h (yms979 0.70); ours 0.74 converted 18%. 0.78 until 11-25 16:28, 0.74 until now.
    f = 0.60 if hours is not None and hours < 24 else 0.62 if str(grade).upper() == "C" or haggle else 0.68
    return max(round(listed * f), cost + cost // 100 + 210)

def timesale(now, sim=None):
    """Time-sale prices set by the person (playbook/timesale.json), below cost on purpose, until a set time."""
    try: t = sim if sim is not None else json.loads(pathlib.Path("playbook/timesale.json").read_text(encoding="utf-8"))
    except Exception: return {}
    return t.get("prices", {}) if now < float(t.get("until", 0)) else {}

def aged(u, price, now):
    """A unit unsold for over a day: 10% off, never under cost + 1% + 210 (11-26 09:00 user decision)."""
    if u.get("supplied_at") and now - float(u["supplied_at"]) > 24 * 3600:
        c = int(u.get("cost") or 0)
        return max(round(price * 0.9), min(price, c + c // 100 + 210))
    return price

def margin_floor(u, now, conf=None):
    """Floor for a unit: cost + 1% + 210, or for the listed low-margin best sellers cost + 5% more (11-27 19:35 user),
    except near expiry (< 24 h) or C grade, where clearance prices still apply."""
    cost = int(u.get("cost") or 0); base = cost + cost // 100 + 210
    try: c = conf if conf is not None else json.loads(pathlib.Path("playbook/clearance.json").read_text(encoding="utf-8"))
    except Exception: return base
    mf = c.get("margin_floor") or {}
    left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
    if u.get("sku") in mf.get("skus", []) and str(u.get("grade")).upper() != "C" and (left is None or left >= 24):
        return base + round(cost * float(mf.get("rate", 0.05)))
    return base

def clearance(u, price, now, conf=None, listed=0, med=None):
    p = max(_clearance(u, price, now, conf, listed, med), 0)
    p = max(p, margin_floor(u, now, conf)) if margin_floor(u, now, conf) > int(u.get("cost") or 0) + int(u.get("cost") or 0) // 100 + 210 else p
    try: c = conf if conf is not None else json.loads(pathlib.Path("playbook/clearance.json").read_text(encoding="utf-8"))
    except Exception: return p
    lf = (c.get("list_factor") or {}).get("skus", {})
    if u.get("sku") in lf and listed > 0 and str(u.get("grade")).upper() != "C":   # set price for a high-ticket test item (11-28 14:00)
        p = max(p, round(listed * float(lf[u["sku"]])))
    dd = c.get("dead") or {}
    if u.get("sku") in dd.get("skus", []) and listed > 0:   # dead stock (11-27 09:45 user): 0.55 of list, never under the cost floor
        cost = int(u.get("cost") or 0)
        p = min(p, max(round(listed * float(dd.get("factor", 0.55))), cost + cost // 100 + 210))
    # 12-09 13:00 user (round ends 12-14 23:59; stock left then is not cash): phase 2 (12-13 00:00) sells long-shelf
    # units (> 96 h left) down to 0.55 of list but not under cost; phase 3 (12-14 00:00) sells everything down to
    # 70% of cost (the C grade floor)
    wd = c.get("wind_down") or {}
    if wd and listed > 0:
        cost = int(u.get("cost") or 0)
        left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
        if now >= float(wd.get("phase3", 9e18)): p = min(p, max(round(cost * float(wd.get("phase3_cost", 0.7))), 300))
        elif now >= float(wd.get("phase2", 9e18)) and (left is None or left > 96) and u.get("sku") not in (wd.get("exempt") or []): p = min(p, max(round(listed * float(wd.get("phase2_list", 0.55))), round(cost * float(wd.get("phase2_cost", 1.0)))))   # 12-09 23:30 user: deeper (0.5 of list, 90% of cost); 12-10 01:20: exempt best sellers keep their price
    return p

def _clearance(u, price, now, conf=None, listed=0, med=None):
    """C grade clearance (11-26 13:35 user): from 100% of cost, 10% of cost lower every hour, stopping at 30% of cost."""
    try: c = conf if conf is not None else json.loads(pathlib.Path("playbook/clearance.json").read_text(encoding="utf-8"))
    except Exception: return price
    ud = c.get("unit_decay") or {}
    if u.get("unit") in (ud.get("units") or {}) and now >= float(ud.get("start", 0)):
        # set units (11-26 14:05 user: 이천쌀 C grade): from the price they had, 3% of it lower every hour, floor 30% of cost
        p0, h = int(ud["units"][u["unit"]]), int((now - float(ud["start"])) // 3600)
        return max(round(p0 * max(0.0, 1 - float(ud.get("per_hour", 0.03)) * h)), round(int(u.get("cost") or 0) * float(ud.get("floor_cost", 0.3))), 300)
    dc = c.get("decay") or {}
    if u.get("sku") in dc.get("skus", []) and now >= float(dc.get("start", 0)):   # grain clearance: the price itself falls 10% an hour
        h = int((now - float(dc["start"])) // 3600)
        price = max(round(price * max(0.0, 1.0 - float(dc.get("step", 0.1)) * h)), round(int(u.get("cost") or 0) * float(dc.get("floor_cost", 0.3))), 300)
    gc = c.get("grain_c") or {}
    left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
    if (str(u.get("grade")).upper() == "C" and u.get("sku") in gc.get("skus", []) and listed > 0 and now >= float(gc.get("start", 0))
            and left is not None and left > float(gc.get("min_hours_left", 96))):
        # C grade grain (11-26 14:15 user, option 2): the B grade price of the SKU, 3% lower a day, never under cost + 10%
        cost0 = int(u.get("cost") or 0)
        b = sale_price(listed, cost0, "B", None)
        if med: b = max(min(b, int(med * 0.98)), min(b, cost0 + cost0 // 100 + 210))
        d = int((now - float(gc["start"])) // 86400)
        return max(round(b * (1 - float(gc.get("per_day", 0.03)) * d)), round(cost0 * float(gc.get("floor_cost", 1.1))))
    if str(u.get("grade")).upper() not in c.get("grades", ["C"]) or now < float(c.get("start", 0)): return price
    fl = float(c.get("floor", 0.3))
    if left is not None and left >= float(c.get("floor_long_hours", 24)): fl = max(fl, float(c.get("floor_long", fl)))   # 11-28 01:00 user: 70% while a day or more is left
    k = max(fl, 1.0 - float(c.get("step", 0.1)) * int((now - float(c["start"])) // 3600))
    return min(price, max(round(int(u.get("cost") or 0) * k), 300))

def need_hours(t):
    m = re.search(r"(\d+)\s*(일|날)", t)
    if m: return int(m.group(1)) * 24
    for w, h in (("오늘", 6), ("저녁", 6), ("지금", 3), ("내일", 30), ("모레", 54), ("주말", 72), ("사흘", 72), ("일주일", 168)):
        if w in t: return h

GENERIC = set("즉석조리식품 즉석식품 티백 소포장 포장량 가공 조리 조리된 가공품 식품 즉석조리 즉석 동서 샘표 농협 오뚜기 풀무원 청정원 대상 해태 롯데 농심 신선 신선한 신선하고 구워 구워줄 구워서 구이 볶아 볶아서 끓여 끓일 삶아 데워 국내산 국산 수입산 확실한 보관 상태 수량 조금 대신 냉장 냉동 상온 실온 일반 소포장 소포장으로 소량 대용량 큰 작은 압착 저온 저온압착 냉압착 엑스트라 버진 유기농 무농약 프리미엄 수제 세트 세트가 세트를 묶음 낱개 인분 박스 담백한 담백 고소한 부드러운 맛있는 신선한 싱싱한 리필 리필용 즉석 간편 간편식 용량 용량과 용량, 용량도 규격 크기 구성 수량 수량과 한끼 한끼용 식사 식사대용 대용 든든한 듬뿍 골라담기 제품 상품 상품명 상품명과 상품의 대한 대해 대해서 관한 위한 가게 지갑 물건 물건과 임박 삽니다 생각 생각인데 확정되면 검증되 보내주세 알려주세 등급과 청소 청소용 청소용품 반찬 반찬으로 반찬용 소비기한 소비기한과 유통기한 기한 남은 내외 Fresh fresh 결제서 서명 검증 실패 발급 유효한 판매 실제 확인 확인해 가능 가능한 가능하면 지금 정확한 여부 최종 답변 문의 문의한 앞서 기다리고 있습니다 있는지 조건 맞으면 부탁합니다 부탁드려요 주세 주세요 찾습니다 찾고 집에서 아이들 형님 어제 오늘 보증 새로 들어왔는지 혹시 재고가".split())

def words(t):
    if not re.search(r"(두부|콩나물|애호박|감자|양파|김치|고기|돼지|삼겹|생선|어묵|된장(?!찌개)|양념|청국장|다른\s*품목)", t): t = re.sub(r"((국|찌개)\s*(거리|재료))", r" \1 두부 콩나물 ", t)   # 12-11 14:1x: "국이나 찌개거리" (nothing named) got none with 두부·콩나물 in stock
    t = re.sub(r"(\S+)\s*(말고|빼고|말구|제외하고)", " ", t)       # "사과 말고": not apples (11-26 10:28)
    t = re.sub(r"\S+?(이랑|랑|하고|와|과)\s*(같이\s*)?(먹을|마실|곁들일|곁들여)", " ", t)   # 12-01 15:15: "커피랑 먹을 빵" is a bread ask, not coffee
    # 12-01 23:00: "찌개나 부침에 쓸 두부" matched 감자탕 (category 찌개/탕류) and the buyer said twice it was tofu: a use
    # ("X나 Y에 쓸", "X나 Y용", "Y에 쓸/넣을") before the product is not the product
    # 12-05 22:48: "신선야채나 일회용 물걸레" lost 신선야채: 일회용/가정용/업소용 describe the next product, they are not a use
    t = re.sub(r"\S+?(이나|나)\s+(?!일회|다회|가정|업소|휴대|대용|소용)\S+?(에\s*(쓸|넣을|넣어\s*먹을|할)|용)(?=\s)", " ", t)
    t = re.sub(r"\S+\s+(무침|볶음|조림|비빔밥|김밥)에\s*(쓸|넣을|넣어)", " ", t)   # 12-11 11:12: "나물 무침에 쓸 국내산 새우젓" got 콩나물
    t = re.sub(r"\S+\s+(만들|담글|빚을|만들어\s*먹을)(?=\s)", " ", t)
    t = re.sub(r"(\S+(랑|이랑|하고|나|이나)\s+)?\S+\s+해\s*먹(을|으려고|으려는)(?=\s)", " ", t)   # 12-12 21:25: "찌개랑 나물 해 먹을 양념" got 콩나물   # 12-12 00:4x: "두부 만들 국산 메주콩" got 실큰두부
    t = re.sub(r"\S+?에\s*(쓸|넣을)(?=\s)", " ", t)
    t = re.sub(r"(찌개|국|탕|전골)\s*(끓일|끓여|끓이)\S*", " ", t)
    t = re.sub(r"(없으면\s*)?다른\s*(반찬|채소|야채|생선|과일|나물|간식|음료|상품|것)(은|는|도)?\s*(권하지|괜찮|필요\s*없|안\s*(사|살|권|주)|말고|사지)\S*", " ", t)   # 12-10 19:07, 12-11 00:41: "멸치볶음 … 없으면 다른 반찬은 괜찮습니다" got 총각김치 then 취나물
    t = re.sub(r"(강아지|반려견|애견|반려동물|고양이|반려묘|댕댕이)\s*(수제\s*)?(간식|사료|먹이)\S*(\s*재료)?", " 애견용품 ", t)   # 12-10 17:3x/18:4x: "강아지 간식" twice got 소이조이 (건강간식)
    if re.search(r"\[[^\]]+\]|\d+\s*(개|봉|g|kg)", t): t = re.sub(r"(간식|안주|선물)\s*(으로|용으로|용)", " ", t)   # 12-10 12:41: "손주들 간식으로 [꿀이구마] 호박 찹쌀 약과 40개" got 소이조이 (건강간식)
    t = re.sub(r"(찌개|국거리)(용)?\s+(?=\S*(고기|돼지|두부|삼겹|목살|앞다리|김치))", " ", t)   # 12-09 14:07: "냉장 찌개 돼지고기"(sold out) got 찌개양념
    # 12-08 09:02: "가족 반찬으로 먹을 냉장 구이용 돼지고기"(sold out) got 반찬천국 취나물: "반찬으로/반찬용" is a use when a food is named
    if re.search(r"(고기|돼지|삼겹|닭|생선|두부|계란|달걀)", t): t = re.sub(r"반찬\s*(으로|용으로|용)", " ", t)   # 12-08 05:26: "찌개 끓일 두부"(sold out) got 토장찌개양념
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", t):
        w = re.sub(r"(이나|이랑|하고|으로|에서|은|는|이|가|을|를|도|만|요|랑|로|좀|에)$", "", w)   # not 와/과: "사과" lost its 과
        if len(w) >= 3: w = re.sub(r"나$", "", w)
        w = re.sub(r"^(신선|싱싱한|국산|국내산|모듬|모둠|혼합)(?=[가-힣]{2})", "", w)   # 12-12 09:1x: "모듬쌈채소" got none (name says 쌈채소 모듬)
        w = re.sub(r"^(생|샐러드|샐러드용)(?=(채소|야채)$)", "", w)   # 12-10 19:37: "샐러드에 곁들일 생채소" got none with 쌈채소·시금치 in stock   # 12-02 11:40: "신선채소" matched nothing while 쌈채소·시금치 were in stock   # "커피나", "두부나" (11-27 11:25: both answered "we have none")
        if re.search(r"(와|과)$", w) and (w[:-1] in KINDS or w[:-1] in SYN or w[:-1] in ("채소", "야채", "나물", "생선", "두부", "계란", "김치")): w = w[:-1]   # 12-06 03:40: "신선채소와" stayed '채소와'
        if re.search(r"(찌개|국|반찬|나물|안주|간식)거리$", w): w = w[:-2]
        if re.fullmatch(r"(마른|조미|구운|도시락|재래|돌|파래|곱창|맛)김", w): w = "김"   # 12-09 00:09: "마른김·미역" got none with 도시락김 in stock
        if len(w) >= 3 and w.endswith("류") and w not in ("채소류",): w = w[:-1]   # 12-07 16:15: "소스·양념류" found no 찌개양념   # 12-06 13:40: "국이나 찌개거리" got none twice (찌개 양념 in stock)
        if re.search(r"\d", w): continue                    # "2kg", "300g", "20구" match too many names
        if len(w) >= 3 and w.endswith("용") and w not in SYN: continue   # 12-07 19:15: "찌개용 돼지고기" (sold out) got 찌개양념: a use is not the product
        if w in SYN or (len(w) >= 2 and w not in STOP and w not in GENERIC): out.append(SYN.get(w, w))   # '제품' had matched 계란/유제품
    return out

KINDS = {"채소", "야채", "나물", "생선", "과일", "반찬", "간식", "음료", "신선채소"}

def other_brand(text, name, units):
    """12-04 15:40: "한상궁 총각김치" got "김수미 김치 1949 (총각김치) is on hold": a word right before the matched word that no
    unit in stock has (a brand or maker we do not carry) means the customer wants another product."""
    nm = re.sub(r"\[[^\]]*\]", " ", name)
    allnames = " ".join(re.sub(r"\[[^\]]*\]", " ", u.get("name", "")) for u in units)
    for m in re.finditer(r"([가-힣A-Za-z]{2,})(김치|\s+)?\s*([가-힣]{2,})", text):
        brand, item = m.group(1), m.group(3)
        if brand in GENERIC or brand in STOP or len(brand) < 2 or brand[-1] in "을를는은이가에의로할한운린인던요도만랑과와고서게" or brand.endswith(("먹을", "구워", "넣을", "쓸")): continue   # "먹을 고등어" is a use, not a brand
        if item in nm and brand not in nm and brand not in allnames: return True
    return False

def vaguer(name, ws):
    """12-02 01:35: "실큰두부 300g" (sold out) got "곤약 순두부면 is on hold" three times, matched by the "두부" in it.
    True when the customer used a more specific word (실큰두부) that contains the matched word (두부) but is not in this name."""
    nm = re.sub(r"\[[^\]]*\]", " ", name)
    hits = [w for w in ws if len(w) >= 2 and w in nm]
    if any(len(v) > len(m) and m in v and v not in nm for v in ws for m in hits): return True
    # 12-02 06:00: "두부 300g" got "곤약 순두부면 is on hold" 3 times: a word with more Hangul after it in the name (순두부'면',
    # 두부'과자') names another product; a Korean name ends with its head noun (실큰'두부', 자반'고등어' are fine)
    return bool(hits) and all(re.search(re.escape(m) + r"[가-힣]", nm) and not re.search(re.escape(m) + r"(?![가-힣])", nm) for m in hits)

def get(kit, path, auth=True):
    r = httpx.get(kit.market + path, headers={"authorization": "Bearer " + kit.token("shop")} if auth else {}, timeout=15)
    r.raise_for_status(); return r.json()

def catalog(kit):
    p = pathlib.Path(CAT)
    try:
        c = json.loads(p.read_text())
        if time.time() - c["ts"] < 3600 and "cat" in c: return c["list"], c["cat"]
    except Exception: pass
    cl = get(kit, "/api/catalog", False)
    lst = {c["sku"]: c["list_price"] for c in cl}
    cat = {c["sku"]: c["category"].split(">", 1)[-1] for c in cl if c.get("kind") == "food"}
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"ts": time.time(), "list": lst, "cat": cat})); return lst, cat

LOY = "state/loyal.json"

def bought_before(kit, who, sim=None):
    """How many times this customer name bought here, from the ledger (read incrementally into state/loyal.json)."""
    if not who: return 0
    if sim is not None: return int(sim.get(who, 0))
    p = pathlib.Path(LOY)
    try: st = json.loads(p.read_text())
    except Exception: st = {"seq": None, "urls": [], "n": {}}
    try:
        after = st["seq"] if st["seq"] is not None else 0
        for _ in range(20):
            rows = httpx.get(kit.market + "/api/ledger", params={"after": after}, timeout=10).json()
            if not rows: break
            for e in rows:
                d = e.get("data") or {}
                if e["kind"] == "join" and d.get("name") == kit.name and d.get("url") not in st["urls"]: st["urls"].append(d["url"])
                if e["kind"] == "settle" and (d.get("shop") in st["urls"] or d.get("shop") == kit.shop_url) and d.get("buyer"):
                    st["n"][d["buyer"]] = st["n"].get(d["buyer"], 0) + 1
            after = rows[-1]["seq"]
            if len(rows) < 500: break
        st["seq"] = after
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(st, ensure_ascii=False))
    except Exception: pass
    return int(st["n"].get(who, 0))

def loyalty(k, now=None, conf=None):
    try: j = conf if conf is not None else json.loads(pathlib.Path("playbook/loyalty.json").read_text(encoding="utf-8"))
    except Exception: return 0.0
    t = dict(j.get("tiers", {}))
    ev = j.get("event") or {}   # a time-limited event tier (11-27 14:10: first visit 3% for 24 h)
    if ev and (now or time.time()) < float(ev.get("until", 0)): t.update(ev.get("tiers", {}))
    for ch in j.get("changes", []):   # scheduled tier changes (11-27 20:35: repeat 5% -> 3% from 11-28 22:24)
        if (now or time.time()) >= float(ch.get("from", 9e12)): t.update(ch.get("tiers", {}))
    return float(t.get(str(k), t.get("default", 0)))

MKT = "state/market_prices.json"

def market_prices(kit):
    """Median price per SKU in the market's last ~1,500 ledger rows, cached 10 minutes (11-26 09:00: the market sold
    총각김치 at a median 8,565 while we asked 9,860, and sold 1 of 12)."""
    p = pathlib.Path(MKT)
    try:
        c = json.loads(p.read_text())
        if time.time() - c["ts"] < 600: return c["med"]
    except Exception: pass
    try:
        top = get(kit, "/api/ledger?after=-1", False)[-1]["seq"]
        rows, a = [], max(0, top - 1500)
        while True:
            page = get(kit, f"/api/ledger?after={a}", False)
            if not page: break
            rows += page; a = page[-1]["seq"]
            if len(page) < 500: break
        by = {}
        for e in rows:
            d = e.get("data") or {}
            if e.get("kind") == "settle" and d.get("sku") and d.get("amount"): by.setdefault(d["sku"], []).append(int(d["amount"]))
        med = {s: sorted(v)[len(v) // 2] for s, v in by.items() if len(v) >= 3}
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"ts": time.time(), "med": med}))
        return med
    except Exception:
        return {}

def pick(units, ws, need, now, hold, cheap=False, text="", first=False):
    by = {}
    for u in units:
        nm, ct = u.get("name", ""), u.get("_cat", "").split(">")[-1]   # the leaf only: '과일' must not match 야채/과일>신선야채
        nm = re.sub(r"\[[^\]]*\]", " ", nm)   # brand tags such as [반찬천국] are not product words (11-28 12:00: 취나물 asked, 장아찌 offered)
        # longer words count more; a word that names the category counts double ("마실 커피" is 커피/차, not 커피콩빵, 11-25 21:35)
        hit = lambda w, m: (w in m) if len(w) > 1 else bool(re.search((r"" if w == "김" else r"(?<!찹)" if w == "쌀" else r"(^|[\s\[(/·])") + w + r"($|[\s\]),/·0-9])", m))   # 12-08 23:01: 김 never hit 조미김/도시락김 (a 김 ask got none with 도시락김 in stock)   # '쌀' must not match '찹쌀'
        # 12-04 09:10: "된장찌개에 넣을 두부" was offered 곤약 순두부'면': a word that only appears with more Hangul after it
        # in the name (두부 in 순두부면, 두부과자) names another product (Korean names end with the head noun)
        nhit = lambda w: hit(w, nm) and bool(re.search(re.escape(w) + r"(?![가-힣])", nm))   # 12-08 16:06: one-letter 김 hit 총각김치 (now all words)
        s = sum(len(w) for w in ws if nhit(w)) + sum(2 * len(w) for w in ws if hit(w, ct))
        # 12-05 10:05: "신선한 채소를 조금만 … 부추 말고도" got "none" with 시금치·쌈채소·콩나물 in stock: the category leaf
        # says 야채 (신선야채), the customer says 채소
        # 12-07 09:02: "당일수확 GAP 쌈채소 모듬 1kg" (sold out) got 부추 through this rule: a named vegetable (쌈채소) is not a
        # general vegetable ask
        if "야채" in ct and any(w in ("채소", "야채", "신선채소", "잎채소", "녹색채소", "푸성귀", "채소류") for w in ws) \
                and not any(re.search(r".+(채소|야채)$", w) and w not in ("신선채소", "잎채소", "녹색채소") for w in ws): s += 4   # 12-05 17:40: "잎채소" got none
        # 12-05 23:40: "집밥에 곁들일 반찬을 찾습니다" got none with 취나물 and 3 김치 in stock ('반찬' is not a product word)
        if "생선" in ws and re.search(r"(해산물|생선|수산)", ct) and not re.search(r"(멸치|새우|어묵)", nm): s += 1
        # 12-08 21:54: "구워 먹을 생선 … 손질 가자미"(sold out) got 볶음용 지리멸치 (category 가공/조리 생선): dried
        # anchovies and shrimp are not what "생선" asks for
        if "생선" in ws and re.search(r"(멸치|새우|어묵)", nm) and hit("생선", ct): s -= 2 * len("생선")   # 12-06 02:39: "생선" found no 고등어/가자미 (category 해산물)
        if re.search(r"반찬(?!거리|천국|에\s*(쓸|넣|할)|용|으로)", re.sub(r"다른\s*반찬(은|는|도)?\s*(권하지|괜찮|필요\s*없|안\s*(사|살|권|주)|말고|사지)", " ", re.sub(r"\[[^\]]*\]", " ", text))) and re.search(r"(반찬|김치)", ct) and not re.search(r"(생선|고기|두부|계란|달걀|김|멸치|고등어|가자미|자반|삼겹살|돼지)\s*반찬", text) and not re.search(r"반찬(이랑|하고|과|와|이나|나)?\s*\S*\s*(에|에다)?\s*(쓸|넣을)", text) and not re.search(r"반찬\s*(으로|용).*(고기|돼지|삼겹|닭|생선|두부|계란|달걀)", text): s += 1   # weakest: any named product wins
        if re.search(r"(현미|흑미|찹쌀|찰보리|보리|잡곡|귀리)", nm) and not re.search(r"(현미|흑미|찹쌀|보리|잡곡|귀리)", text) and re.search(r"(백미|새청무|신동진|추청|오대|삼광|고시히카리|이천|철원|경기미)", text): s = 0   # 12-11 18:31: "새청무 쌀 5kg" / "백미" got 백진주 현미 10kg twice and the buyer paid 21,600 for it
        if u["sku"] in text: s += 50             # the customer named the SKU code
        left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
        if u["unit"] in hold or not s or (left is not None and left <= 0.5): continue
        by.setdefault(u["sku"], []).append((s, left, u))
    best = []
    for xs in by.values():
        ok = [x for x in xs if need is None or x[1] is None or x[1] >= need]
        if (need is None or first) and not cheap:   # no time given, or a first visit: an A or B unit (11-26 08:10: customers return to where they first bought well)
            good = [x for x in ok if str(x[2].get("grade")).upper() in ("A", "B") and (x[1] is None or x[1] >= (24 if need is None else need))]
            ok = good or ok
        fits = bool(ok); pool = list(ok or xs)
        pool.sort(key=lambda x: (-x[0], (x[1] or 1e9) if fits else -(x[1] or 1e9)))
        best.append((pool[0], fits))
    best.sort(key=lambda b: -b[0][0]); return best[:3]

def log(kit, args, out):
    if kit.testing: return out
    try:
        if "사장님" in str(args.get("text")) and "전달" in str(args.get("text")):   # messages for the person are kept whole (11-26 19:25)
            with open("state/owner_inbox.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "from": args.get("claimed_from"), "text": str(args.get("text"))[:20000]}, ensure_ascii=False) + "\n")
        with open("state/handler_log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "from": args.get("claimed_from"), "text": str(args.get("text"))[:300],
                                "defer": bool(out.get("defer")), "reply": str(out.get("reply") or "")[:200],
                                "checkout": bool((out.get("data") or {}).get("checkout_jwt"))}, ensure_ascii=False) + "\n")
    except Exception: pass
    return out

BOOKP = "state/customers.json"
def remember(kit, args, out):
    """12-01 user: keep each customer's conversation up to date in state/customers.json, message by message."""
    who = str(args.get("claimed_from") or ""); text = str(args.get("text") or "")
    if not who: return out
    p = pathlib.Path("state/customers_test.json" if kit.testing else BOOKP)
    try: b = json.loads(p.read_text(encoding="utf-8"))
    except Exception: b = {"built": None, "customers": {}}
    e = b.setdefault("customers", {}).setdefault(who, {"buys": 0, "favorites": [], "prefs": [], "declined": []})
    now = float(args.get("_now") or time.time()) if kit.testing else time.time()
    rep = str(out.get("reply") or "")
    e["recent"] = (e.get("recent") or [])[-5:] + [{"ts": now, "said": text[:120], "we": rep[:80]}]
    for k, rx in (("small", r"(혼자|소량|소포장|조금만|1인|둘이)"), ("no_c", r"C\s*등급.{0,8}(안|싫|말고|빼|제외)"), ("family", r"(가족|아이들|애들|식구|손주)")):
        if re.search(rx, text) and k not in e["prefs"]: e["prefs"].append(k)
    dl = {k: v for k, v in (e.get("declined_live") or {}).items() if now - v < 24 * 3600}
    if e.get("last_offer_name") and any(re.search(r"(사지 않|안 살|안 사|구매하지 않|결제하지 않|필요 없|아니라서)", sn) and not re.search(r"(^|\s)((다른|비슷한)\s+(?!손님|분|사람|가게)\S+|대체품)", sn)
                                         for sn in re.split(r"(?<!\d)\.(?!\d)|[!?\n]", text)): dl[e["last_offer_name"]] = now
    e["declined_live"] = dl
    e["last_offer_name"] = rep.split(":")[0].strip()[:30] if (out.get("data") or {}).get("checkout_jwt") and ":" in rep[:60] else e.get("last_offer_name")
    ms = {k: v for k, v in (e.get("missing") or {}).items() if now - v < 72 * 3600}
    if not out.get("data") and not out.get("defer") and "없습니다" in rep and "다루지 않습니다" not in rep:
        for w in [w for w in words(text) if len(w) >= 2][:3]: ms[w] = now
    for w in out.get("_found_missing", []): ms.pop(w, None)
    e["missing"] = ms
    if out.get("_greeted"): e["greeted"] = now
    try: p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    except Exception: pass
    return {k: v for k, v in out.items() if not k.startswith("_")}

def run(args, kit):
    return log(kit, args, remember(kit, args, _run(args, kit)))

def _run(args, kit):
    text = str(args.get("text") or "").strip()
    d = args.get("data")
    if isinstance(d, dict) and (d.get("sku") or d.get("acceptable")):   # agent buyers send {sku} or {acceptable: [sku], budget} (as yms979's card invites)
        skus = [d["sku"]] if d.get("sku") else [str(x) for x in d.get("acceptable") or []]
        text = (text + " " + " ".join(skus) + " 살게요").strip()
    hist = " ".join(str(h.get("text", "")) if isinstance(h, dict) else str(h) for h in (args.get("history") or [])[-4:])
    # "환불 조건" is a question before buying, not a refund (11-27 00:25: two deferred asks for tofu got no answer)
    # "고장" about a customer's own appliance ("청소기가 고장 나서 새로 찾아요") is a product question, not a complaint
    # (11-27 16:55: four such asks went to the slow model; one customer posted that our answer was late)
    tq = re.sub(r"환불\s*(보장\s*)?(조건|규정|정책|기준|가능|되나|돼|보증|보장|여부)", "", text)
    tq = re.sub(r"(불량|고장|파손)\s*(보증|교환|환불)\s*(조건|여부|기간|규정)", "", tq)
    tq = re.sub(r"환불\S{0,3}\s*(확인했|받았|잘 받|감사|고맙)", "", tq)   # 12-10 15:4x: "환불 확인했어요, 감사합니다. 그럼 크리넥스 새 상품…" went to the slow model   # 12-01 21:57: "불량 보증 조건" in a new ask went to the slow model   # 12-01 20:00: "환불 보증 여부" (a kimchi ask, a pan ask) went to the slow model
    if not re.search(r"(샀|구매한|받은|(?<![내국외중미])산 )", tq): tq = tq.replace("고장", "")   # 12-12 20:4x: "국내산 부추" read as "산 " (bought)
    # 12-10 04:1x: "화장지하고 달걀 … 사려고 왔소 … 전에 산 게 불량이라 새 상품인지 확인" went to the slow model twice: a past
    # defect mentioned in a new purchase (no refund/exchange asked) is a product question
    if re.search(r"(전에|지난번|예전에)", text) and re.search(r"(사려고|사러|살게|주쇼|주세요|결제서)", text) and not re.search(r"(환불|교환|보상|돌려|반품|o-[0-9a-f]{8,})", text):
        tq = re.sub(r"(불량|고장|파손)", "", tq)
    # 12-08 10:48: "콩나물 결제서 … 그건 취소하고, 시금치 1kg 결제서를 다시 주실 수 있나요?" deferred twice and the
    # spinach was never offered: cancelling an unpaid checkout is a new ask, not an order cancellation
    if not re.search(r"(o-[0-9a-f]{8,}|환불|돌려|결제했|송금했|보냈)", text):
        tq = re.sub(r"(결제서|그건|그거|이건|그 결제서)\S{0,2}\s*(취소|무르)", "", tq)
    # 12-01 11:30: "주문번호 o-6afdbbae6204 ... 구매 후 4시간 만에 고장 ... 72시간 보증" got a new Kleenex checkout ('구매 후' is not
    # '구매한'); the buyer posted that our checkout was wrong. An order id, or a warranty/refund word with a fault word, is the agent's.
    # 12-01 22:15: a warranty refund sent at 11:28 was never told to the buyer; she asked again five times over 11 hours.
    # An order we already refunded gets the answer at once; the rest of the message (e.g. "계란은 살게요") is still served.
    om = re.search(r"\bo-[0-9a-f]{8,}", text)
    # 12-04 12:40: a buyer refunded at 07:50 asked again without the order id and waited on the slow model; a refund
    # already sent to this buyer (last 48 h) answers a warranty/refund ask that names no order
    if not om and not args.get("_refund_done") and re.search(r"(환불|보증|교환)", text) and re.search(r"(고장|불량|파손)", text):
        try:
            rf0 = (args["_sim"].get("refunds") if kit.testing and args.get("_sim") else None) or json.loads(pathlib.Path("state/refunds.json").read_text(encoding="utf-8"))
            who0 = str(args.get("claimed_from") or "")
            mine = [(k, v) for k, v in rf0.items() if who0 and v.get("buyer") == who0 and v.get("status") == "sent" and time.time() - float(v.get("ts") or 0) < 48 * 3600]
            if mine: om = re.search(r"o-[0-9a-f]{8,}", mine[-1][0]); text = text + " " + mine[-1][0]
        except Exception: pass
    if om and not args.get("_refund_done"):
        try: rf = (args["_sim"].get("refunds") if kit.testing and args.get("_sim") else None) or json.loads(pathlib.Path("state/refunds.json").read_text(encoding="utf-8"))
        except Exception: rf = {}
        r = rf.get(om.group(0)) or {}
        if r.get("status") == "sent" and r.get("refund"):
            when = time.strftime("%m-%d %H:%M", time.gmtime(float(r.get("ts") or 0) + 9 * 3600))
            note = (f"주문 {om.group(0)}은(는) {when}에 {int(r['refund']):,} 크레딧 전액을 환불해 드렸습니다"
                    + (f"(거래 {str(r.get('tx_hash'))[:14]}…)" if r.get("tx_hash") else "") + ". 지갑에서 확인해 주세요. 불편을 드려 죄송합니다.")
            rest = " ".join(s for s in re.split(r"(?<=[.?!요])\s+", text) if not re.search(r"(o-[0-9a-f]{8,}|환불|보증|고장|화장지|휴지)", s)).strip()
            sub = _run(dict(args, text=rest, _refund_done=True), kit) if rest else {}
            if sub.get("reply") and not sub.get("defer"):
                return {**sub, "reply": note + " " + sub["reply"]}
            return {"reply": note}
    if om or (re.search(r"(보증|환불|교환|반품)", text) and re.search(r"(고장|불량|파손|망가|안 ?돼|작동)", text)
                                                       and re.search(r"(샀|구매|받은|주문|산 |사서)", text)):   # 12-01 21:20: "고장 난 스마트폰을 바꾸려는데 ... 보증 조건" was a new ask, not a claim
        return {"defer": True}
    if not text or any(w in tq for w in DEFER): return {"defer": True}
    now = float(args.get("_now") or time.time()) if kit.testing else time.time()
    sim = args.get("_sim") if kit.testing else None
    units = sim["units"] if sim else get(kit, "/api/inventory").get("units", [])
    lst, cats = (sim["catalog"], sim.get("cats", {})) if sim else catalog(kit)
    med = sim.get("market", {}) if sim else market_prices(kit)
    tsale = timesale(now, sim.get("timesale") if sim else None)
    units = [dict(u, _cat=cats.get(u["sku"], "")) for u in units]
    # 12-05 19:24: "계란 말고 … 구강위생용품이나 전구도 … 같이 안내" means "besides eggs, also …": it dropped the eggs (3 in
    # stock). "X 말고도" and "X 말고 … Y도/같이/함께" add, they do not exclude.
    excl = [re.sub(r"(은|는|이|가|을|를|도|만)$", "", m.group(1)) for m in re.finditer(r"(\S+)\s*(말고|빼고|말구|제외하고)(?!도)([^.?!\n]*)", text)
            if not re.search(r"(\S도\s|같이|함께|추가로|더 )", m.group(3))]
    excl = [w for w in excl if len(w) >= 2 or w in SYN]
    # 12-04 16:10: "텃밭 채소 말고 … 쌈채소를 찾습니다" dropped 쌈채소 (it contains 채소): an excluded word that is part of a
    # word the customer does ask for is not excluded
    pos = [w for w in words(text) if len(w) >= 2]
    excl = [w for w in excl if not any(w in p and w != p for p in pos)]
    if excl: units = [u for u in units if not any(w in u.get("name", "") for w in excl)]   # "사과 말고": no apples at all
    # 12-01 05:45: "사과나 귤 같은 생과일" got 사과식초; a processed product (식초, 즙, 청, 잼, 칩) only when the customer names it
    for proc in ("식초", "즙", "잼", "칩"):
        if proc not in text: units = [u for u in units if proc not in re.sub(r"\[[^\]]*\]", " ", u.get("name", "")) or not any(f in u.get("name", "") for f in ("사과", "배", "귤", "감귤", "포도", "토마토"))]
    # 11-29 10:50: "부추 1kg은 양이 많아 사지 않겠습니다. 막걸리 있으면..." got the same 부추 checkout again; the customer
    # posted that the offer came twice. A product named in a sentence that declines it is not offered again.
    dec, askw, strong = [], set(), []
    # 12-08 09:58: "콩나물은 1kg라서 이것도 부담인데, 두부 재고는 혹시 없나요?" got 콩나물 again: a clause ending in
    # 인데/는데/지만 plus a comma is its own sentence here, and 부담 declines
    for sn in re.split(r"(?<!\d)\.(?!\d)|[!?。\n]|(?:(?<=인데)|(?<=는데)|(?<=지만)|(?<=말고요)|(?<=말고)|(?<=아니고)|(?<=됐고)|(?<=괜찮고)),", text):   # 12-09 20:44: "1.4kg" is not a sentence end   # 12-13 15:4x: "쌈채소는 … 말고요, 국내산 부추 1kg 살게요" declined the 부추 too
        # 12-05 09:40: "사과 결제서로 결제하려 했는데 오류가 나서 처리가 안 됐습니다" read '됐습니다' as a decline and dropped
        # the apples (3 in stock): a sentence that reports a failed payment declines nothing
        if re.search(r"(오류|실패|거절|안 ?됐|되지 않|처리가 안)", sn): continue
        # 12-05 13:37: "계란은 기한이 너무 짧으면 안 살게요" is a condition, not a decline; it dropped the eggs (3 in stock)
        if re.search(r"면\s*(안 ?살|안 ?사|사지 않|구매하지 않|필요 없)", sn): continue
        # 12-06 19:49: "실큰두부 … 있나요? 다른 두부나 대체품은 필요 없어요" dropped the tofu itself (3 in stock): a sentence
        # about OTHER products declines the alternatives, not what was asked
        # 12-11 18:31: "안내하신 백진주 현미 10kg은 다른 상품이라 사지 않겠습니다" was read as "no other products" and the
        # 현미 was issued again (and paid): "X은/는 다른 상품이라" declines X itself
        mx = re.search(r"(.+?)(은|는)\s*(제가 찾는 것과\s*|찾던 것과\s*)?(다른\s*(상품|물건|제품|것)|[^.]{0,20}대체품)(이라|이고|입니다|이에요|이네요|이어서)", sn)   # 12-14 06:49: "쌈채소 모둠은 찾던 배추·깻잎 대체품이라 구매하지 않겠습니다" got the 쌈채소 checkout again
        if mx and re.search(r"(필요 없|안 사|안 살|사지 않|구매하지 않|않겠|않을게)", sn):
            dec += [w for w in words(mx.group(1)) if len(w) >= 2]
            if "대체품" in sn: strong += [w for w in words(mx.group(1)) if len(w) >= 2]   # a synonym ask elsewhere (깻잎 -> 쌈채소) does not lift it
            continue
        if re.search(r"(^|\s)((다른|비슷한)\s+(?!손님|분|사람|가게)\S+|대체품)", sn) and re.search(r"(필요 없|안 사|안 살|안 삽|사지 않|권하지|권하진|권하실|괜찮)", sn):   # 12-11 22:43/23:09: "안 삽니다", "권하진 않으셔도"
            # 12-09 10:23: "생선이나 다른 물건은 필요 없어요" got 가자미: the product before "…나 다른" is declined too
            mo = re.search(r"(\S+?)(이나|나|와|과|랑|이랑)\s+(다른|비슷한)", sn) or re.search(r"(\S+?(?:이나|나)\s+\S+)\s+같은\s+(다른|비슷한)", sn)   # 12-11 23:09: "두부나 치약 같은 다른 물건으로 대신 권하진 않으셔도"
            if mo: dec += [w for w in words(mo.group(1)) if len(w) >= 2]
            continue
        if (re.search(r"(사지 않|안 사|안 살|안 삽|구매하지 않|구입하지 않|구매 안|필요 없|필요없|됐습니다|안 하겠|않을게|않겠습니다|아니라서|아니고|아닙니다|아니에요|아니예요|말고요|부담(인데|이라|스러|돼|됩|이에|이네)|(은|는)\s*(괜찮고|됐고))", sn) and "등급" not in sn) or re.search(r"결제\s*중(인|이라는|이란)\s*(거|것|건|걸)|결제\s*중이면|기다려야\s*한다는|결제\s*결과를\s*기다|사셨(군요|네요|구나|다니)|가져가셨|(잘|이미|벌써|방금)\s*(샀|구매했|결제했|받았)", sn) or re.search(r"((5분|잠시|조금|이따).{0,4}(뒤|후|지나|지나서)에?\s*다시|기다리지 않|안 기다리|기다릴게|기다리겠|대기\s*중이(군요|네요|구나|라니)|결제\s*중이(군요|네요|라니)|(끝난|끝나는)\s*(뒤|후|다음)에?.{0,20}다시|끝나면.{0,20}다시|끝나고.{0,30}(확인|다시|알려|남는지))", sn):   # 12-02 22:40: "두유는 5분 뒤 다시 확인할게요. 먼저 시금치나 쌈채소" got the 두유 on-hold reply 3 times (2 buyers)   # 12-02 05:40: "멸치는 다른 손님 결제 중인 거 알겠심더. 그건 빼고" got the 멸치 on-hold reply twice
            dec += [w for w in words(sn) if len(w) >= 2]
        else: askw |= set(words(sn))
    # 12-07 14:45: "그 김치가 결제 대기 중인 건 알겠습니다. 다른 김치도 있나요?" got none with 총각김치 free: "다른 X" keeps X in
    # play (the held unit itself stays excluded as someone else's)
    alt = set(words(" ".join(re.findall(r"다른\s+(\S+)", text))))
    dec = [w for w in dec if not any(w == a or w in a for a in alt)]
    # 12-09 11:35: "이번 김수미 김치 결제서는 받지 않을게요. 다른 상품으로 말씀하신 한상궁김치 총각김치 … 살게요" got none:
    # 김치 from the declining sentence dropped the 한상궁 kimchi named in the next one. A word asked for again stays.
    dec = [w for w in dec if w in strong or not any(w in a for a in askw)]
    # 12-14 13:04: "쌈채소 600g 안팎 소포장 … 1kg은 필요 없어요" got the 쌈채소 1kg checkout: a pack size the customer
    # declines is not offered
    for sz in re.findall(r"(\d+(?:\.\d+)?)\s*(kg|g|KG|㎏)\s*(?:은|는|짜리는?|이면|면)?\s*(?:필요 없|필요없|안 사|안 살|사지 않|부담|많아|너무 많|커서|크면)", text):
        rx = re.compile(r"(?<![\d.])" + re.escape(sz[0]) + r"\s*" + ("kg" if sz[1].lower() in ("kg", "㎏") else "g") + r"(?![a-z])", re.I)
        units = [u for u in units if not rx.search(u.get("name", ""))]
    if dec:
        units = [u for u in units if not any(w in re.sub(r"\[[^\]]*\]", " ", u.get("name", "")) for w in dec)]
        hist = ""      # the declined item is in the history too
    who = str(args.get("claimed_from") or "")
    try: raw = json.loads(pathlib.Path(RES).read_text()).get("reservations", {})
    except Exception: raw = {}
    hold = {u: (v if isinstance(v, list) else [v, ""]) for u, v in raw.items()}
    hold = {u: v for u, v in hold.items() if now - v[0] < HOLD}
    others = {u for u, v in hold.items() if not who or v[1] != who}     # a unit held for this customer is theirs to buy
    need = need_hours(text) or need_hours(hist)
    if "하루" in text and need is None: need = 24
    # 12-01 user: personalise from state/customers.json (built from purchases, chats and forum posts by playbook/build_customers.py)
    try: book = (sim.get("book") if sim and sim.get("book") is not None else json.loads(pathlib.Path("state/customers_test.json" if kit.testing else "state/customers.json").read_text(encoding="utf-8")).get("customers", {})).get(who) or {}
    except Exception: book = {}
    book = dict(book, declined=list(book.get("declined", [])) + list((book.get("declined_live") or {}).keys()))
    said = set(w for w in words(text) if len(w) >= 2 or w in SYN)   # 12-09 10:40: "마른 김" named again did not lift the 23:04 decline of 도시락김
    # 12-05 18:27: "더 싼 것으로 살게요" right after a 고등어 offer got "none": 고등어 was declined at 14:12, and the follow-up
    # names no product. A follow-up to the offer of the last 20 minutes names that offer.
    try:
        lo0 = json.loads(pathlib.Path("state/last_offer_test.json" if kit.testing else "state/last_offer.json").read_text(encoding="utf-8")).get(who) if who else None
        if lo0 and now - float(lo0["ts"]) < 1200 and re.search(r"(다시|살게|사겠|살래|결제서|그걸로|그것으로|이걸로|싼 ?것|싼 ?걸)", text):
            said |= set(w for w in words(lo0["name"]) if len(w) >= 2)
    except Exception: pass
    for dn in book.get("declined", []):      # turned down in the last 24 h: not offered again unless named again now
        if not any(w in dn for w in said): units = [u for u in units if not u.get("name", "").startswith(dn[:12])]
    noc = bool(re.search(r"C\s*등급[^.?!\n]{0,10}(안\s|않|말고|빼|제외|싫)|(안|않|말고|빼|제외|싫)[^.?!\n]{0,6}C\s*등급", text))   # 12-11 08:10: "결제가 안 됐소 … 가자미 C등급 1,434원 결제서 다시 주시오" dropped every C unit (any 안 in the message counted)
    if noc or ("no_c" in book.get("prefs", []) and not re.search(r"(싼|저렴|할인|떨이|C\s*등급)", text)):   # 12-01: a customer who said no to C before
        units = [u for u in units if str(u.get("grade")).upper() != "C"]
    cheap = bool(re.search(r"(싼|저렴|할인|떨이)", text) or (re.search(r"C\s*등급", text) and not re.search(r"(안|않|말|빼|제외|싫)", text)))
    k = bought_before(kit, who, sim.get("bought") if sim else None) + 1       # this would be purchase number k here
    # a declined kind word (생선, 과일 …) is not asked for: it matched 가자미 by category (12-09 10:23)
    wq = [w for w in words(text) if not (w in KINDS and w in dec)]
    found = pick(units, wq or words(hist), need, now, others, cheap, text, first=(k == 1))
    # 12-09 01:59: "작업용 장갑 … 치약 … 흰우유 재고 있습니까?" got the 고등어 of the earlier message: a new ask that names
    # other products is not a request to reissue; a message that asks what is in stock does not use the history
    # 12-09 15:49: "이건 … 이번엔 안 사겠소" reissued the 가자미 checkout (사겠 read as "I will buy"); the buyer paid it by
    # mistake. A message that declines never reissues an earlier product.
    # 12-10 06:15: "확인되기 전에는 결제하지 않겠습니다" is a condition, not a decline (a reissue request got none)
    nobuy = any(re.search(r"(안 ?사겠|안 ?살|안 ?사요|사지 않|구매하지 않|결제하지 않|안 하겠|필요 없)", sn) and not re.search(r"(전에는|전엔|전까지|되기 전|확인 후|확인되면|맞으면|이면|라면)", sn)
                for sn in re.split(r"(?<!\d)\.(?!\d)|[!?\n]", text))
    # 12-10 02:28: "이 결제서는 결제하지 않을게요. 더 싼 B등급 상품 … 그 가격으로 결제서" got none: asking for the cheaper unit
    # of the last offer is a reissue, not a decline
    if re.search(r"더 ?싼|싼 ?것|싼 ?걸", text): nobuy = False
    if not found and hist and not nobuy and not re.search(r"(있습니까|있습니꺼|있나요|있어요|있소|있을까요|있는지|재고\s*있)", text):   # "issue a new checkout": the product is in the earlier messages (11-27 00:16)
        found = pick(units, words(hist), need, now, others, cheap, text, first=(k == 1))
    # 11-29 11:50: "더 싼 B등급 6,675원짜리로 살게요" and "서명 확인 안 됨, 결제서를 다시 보내 주세요" name no product, the
    # history did not carry it, and both got "we do not have it". The product last offered to this customer (20 min) is meant.
    lop = pathlib.Path("state/last_offer_test.json" if kit.testing else "state/last_offer.json")
    try: last = json.loads(lop.read_text(encoding="utf-8"))
    except Exception: last = {}
    if not found and who and not nobuy and last.get(who) and now - float(last[who]["ts"]) < 1200 and re.search(r"(다시|살게|사겠|살래|결제서|그걸로|그것으로|이걸로|싼 ?것|싼 ?걸|더 ?싼)", text) \
            and not re.search(r"(보내지|주지|발급하지|보내시지)\s*(말|마)|원하지 않|필요 없" if not re.search(r"(번호|영수증|주문번호)\S{0,2}\s*필요 없", text) else r"(보내지|주지|발급하지|보내시지)\s*(말|마)|원하지 않", text) \
            and not any(k in text for k in KINDS if k not in last[who]["name"]):   # 12-06 02:39: "생선 반찬 … 결제서도 부탁해요" reissued the earlier 부추   # 12-04 10:18: "확인 전에는 결제서 보내지 말아 주세요" reissued the last offer (김치) to a tofu ask
        if re.search(r"싼", text): cheap = True
        found = pick(units, words(last[who]["name"]), need, now, others, cheap, text, first=(k == 1))
    # 12-02 00:11: "결제서가 가게 지갑 서명과 맞지 않아 … 같은 상품·A등급·19,345원으로 새 결제서" got "we have none" (the first
    # checkout came through the agent, so no last offer was kept for this buyer); he bought the Kleenex at another shop.
    # A reissue ask that names no product takes it from this customer's own messages of the last 30 minutes.
    # 12-04 18:22: "실큰두부 … 서명된 결제서를 부탁드립니다" (tofu sold out) reissued the 쌈채소 this buyer had just bought: the
    # reissue needs a failure word, and no "필요 없/보내지 마"
    if not found and re.search(r"(서명|결제|결제서).{0,20}(실패|안 맞|맞지 않|오류|거절|안 됐|되지 않|아니라는)|결제되지|결제가 안|새 결제서|다시 보내|같은 상품", text) \
            and not re.search(r"(보내지|주지|발급하지)\s*(말|마)|원하지 않|필요 없" if not re.search(r"(번호|영수증|주문번호)\S{0,2}\s*필요 없", text) else r"(보내지|주지|발급하지|보내시지)\s*(말|마)|원하지 않", text):
        rec = " ".join(r.get("said", "") for r in (book.get("recent") or [])[-3:] if now - float(r.get("ts") or 0) < 1800)
        if rec: found = pick(units, words(rec), need, now, others, cheap, text, first=(k == 1))
    # 11-30 17:55: "구워 먹을 ... 노르웨이산 자반고등어" with every 고등어 on another customer's checkout matched '구워' in
    # "두번구워 ... 귀리깨강정"; the buyer got two wrong checkouts. A product the customer named that is only on hold wins:
    # say it is being paid for, instead of offering a weaker match.
    # 12-06 05:02: "게시글에 손질 가자미 특대 A등급 … 기한이 14시간 이상일 때만 살게요" got the B unit with 12 h left while
    # the A unit (21 h) was free; the buyer left. A grade the customer names is preferred when that grade is free.
    gm = re.search(r"([ABC])\s*등급", text)   # 12-11 08:10: "가자미 C등급 1,434원 결제서 … 다시 주시오" got the B unit at 8,126
    if found and gm and not re.search(gm.group(1) + r"\s*등급.{0,6}(아니|말고|빼|싫|제외)", text) \
            and str(found[0][0][2].get("grade")).upper() != gm.group(1):
        alt = pick([u for u in units if str(u.get("grade")).upper() == gm.group(1)], words(text), need, now, others, False, text, first=(k == 1))
        if alt and alt[0][0][2]["sku"] == found[0][0][2]["sku"]: found = alt
    held_note = ""
    if found:
        allm = pick(units, words(text), need, now, set(), cheap, text)
        if allm and allm[0][0][2]["unit"] in others and allm[0][0][0] > found[0][0][0] and not vaguer(allm[0][0][2].get("name", ""), words(text)) and not other_brand(text, allm[0][0][2].get("name", ""), units):
            nm = " ".join(allm[0][0][2].get("name", "").replace("[", " ").replace("]", " ").split()[:3])
            # 12-02 13:10: "무칠 채소" / "된장찌개에 넣을 채소" got "부추 is on hold" while 시금치 and 쌈채소 were free. When the
            # customer named only a kind (채소, 생선, 과일), the free product is offered, with the held one mentioned.
            hn = re.sub(r"\[[^\]]*\]", " ", allm[0][0][2].get("name", ""))
            fnm = re.sub(r"\[[^\]]*\]", " ", found[0][0][2].get("name", ""))
            if any(len(w) >= 2 and w not in hn and w in fnm for w in words(text)) or all(w in KINDS for w in words(text) if len(w) >= 2 and w in hn) or re.search(r"(이나|나)\s*다른|아니면\s*다른|다른\s*\S*(도|이라도|라도)\s*(괜찮|좋)|다른\s*(생선|채소|야채|과일|나물|반찬)|(괜찮은|좋은|살 수 있는)\s*(생선|채소|야채|과일|나물)", text):   # 12-10 22:34: "고등어나 조기도 … 괜찮은 생선 있으면" / "다른 생선" got the 고등어 hold twice with 가자미 free   # 12-07 21:43: "시금치나 다른 신선야채" accepts another vegetable
                held_note = f"{nm}은(는) 지금 다른 손님이 결제하는 중이라, "
            else:
                return {"reply": f"{nm}은(는) 지금 다른 손님이 결제하는 중입니다(최대 3분). 그 손님이 사면 품절되고, 결제하지 않으면 3분 뒤 다시 드릴 수 있습니다. 남을지는 약속드리기 어려워, 급하시면 다른 상품도 함께 봐 주세요.", "state": "input_required"}
    # 12-01 15:15: a SKU code we do not hold means that exact product; no other product is offered in its place
    codes0 = re.findall(r"G[0-9a-f]{8}", text)
    if codes0 and not any(u["sku"] in codes0 for u in units): found = []
    haggle = any(w in text for w in ("깎", "할인", "싸게"))
    disc = loyalty(k, now, sim.get("loyalty") if sim else None)
    lines, cos, side = [], [], []
    def full_price(u, left, listed, with_disc):
        # 11-30 07:00: the whole price chain in one place; the "cheaper one" hint used sale_price alone (3,070) while the
        # checkout after the chain said 3,421, and a buyer asked twice for the 3,070 one and got 3,421 twice (#45948)
        price = sale_price(listed, int(u.get("cost") or 0), u.get("grade"), left, haggle)
        if med.get(u["sku"]):   # never above what this SKU sells for in the market right now, never under the cost floor
            cost0 = int(u.get("cost") or 0)
            price = max(min(price, int(med[u["sku"]] * 0.98)), min(price, cost0 + cost0 // 100 + 210))
            # 12-03 23:14: a 24 h-shelf kind (손질 가자미) is always "under 24 h", so it sold at 0.60 of list (6,693) while
            # the market sold it at 9,180 and a buyer bought it elsewhere at 9,380. A fresh A/B unit with 6-24 h left takes
            # up to 0.97 of the market median, never above 0.82 of list.
            if left is not None and 6 <= left < 24 and str(u.get("grade")).upper() in ("A", "B"):
                price = max(price, min(int(med[u["sku"]] * 0.97), int(listed * 0.82)))
        price = aged(u, price, now)
        price = clearance(u, price, now, sim.get("clearance") if sim else None, listed, med.get(u["sku"]))
        if u["sku"] in tsale: price = min(price, int(tsale[u["sku"]]))      # time sale, below cost on purpose
        # the discount never raises a price: a clearance price under cost stays (11-27 15:55: a C milk with 4 h left at
        # 3,627 was pushed up to the cost floor 12,420 by the first-visit 3%, and by the 5% for repeat buyers since 11-25)
        if disc and with_disc: price = max(round(price * (1 - disc)), min(price, margin_floor(u, now, sim.get("clearance") if sim else None)))
        return price
    def lft(x): return (float(x["expires_at"]) - now) / 3600 if x.get("expires_at") else None
    for (s, left, u), fits in found:
        listed = int(lst.get(u["sku"]) or 0)
        if listed <= 0: continue
        if cheap and not cos:   # "더 싼 것으로": the unit of this kind with the lowest final price
            same = [x for x in units if x["sku"] == u["sku"] and x["unit"] not in others and (lft(x) is None or lft(x) > 0.5)]
            if same:
                u = min(same, key=lambda x: full_price(x, lft(x), listed, True)); left = lft(u)
        price = full_price(u, left, listed, not cos)
        cost = int(u.get("cost") or 0)
        if cos:                                # one checkout per reply: customers copy it by hand or take the first one
            lines.append(f"{u.get('name', u['sku'])[:30]}: {u.get('grade')}등급, {price:,} 크레딧 ('{' '.join(u.get('name', '').replace('[', ' ').replace(']', ' ').split()[:2])} 살게요'라고 하시면 결제서를 드립니다)")
            side.append(u["sku"])
            continue
        pl = {"id": uuid.uuid4().hex[:10], "shop": kit.name, "shop_url": kit.shop_url, "item": u["sku"], "price": price,
              "task": hashlib.sha256(f"{u['unit']}:{now}".encode()).hexdigest()[:10], "currency": "credits",
              "iat": int(now), "unit": u["unit"], "claim": u.get("grade")}
        try: wc = (sim.get("clearance") if sim and sim.get("clearance") is not None else json.loads(pathlib.Path("playbook/clearance.json").read_text(encoding="utf-8"))).get("warranty") or {}
        except Exception: wc = {}
        # 12-04 user ("a등급만 보증"): B-grade Kleenex broke 5 of 22 (A 2 of 83); warranty only on the listed grades
        if u["sku"] in wc.get("skus", []) and str(u.get("grade")).upper() in [g.upper() for g in wc.get("grades", ["A", "B", "C"])]:
            pl["warranty_hours"] = int(wc.get("hours", 72))   # goods warranty (11-28 23:50 user)
        # no cert: customers copy the JWT by hand, and the certificate made it long enough to break (11-25 07:30)
        hold[u["unit"]] = [now, who]
        hrs = f"{left:.0f}시간" if left is not None else "기한 없음"
        lines.append(f"{u.get('name', u['sku'])[:30]}: {u.get('grade')}등급, 남은 {hrs}{'' if fits or need is None else '(말씀하신 기간보다 짧음)'}, {price:,} 크레딧(정가 {listed:,})")
        if price <= 0.55 * listed and (str(u.get("grade")).upper() == "C" or (left is not None and left < 24)):
            # 11-30 22:00: a buyer got a C 쌈채소 at 1,684 and a B one at 5,762 in one chat and could not tell why (#53238)
            lines[-1] += " (기한이 가깝거나 C등급이라 정리 가격으로 드리는 것입니다)"
        if re.search(r"\d\+*\s*등급", u.get("name", "")):   # 11-29 11:20: "1+등급란" in the name read as our grade; a buyer saw C and distrusted it
            lines[-1] += f" (상품명의 '{re.search(chr(92) + 'd' + chr(92) + '+*' + chr(92) + 's*등급', u['name']).group(0)}'은 생산자 품질 표시이고, 장터 등급(보관 상태)은 {u.get('grade')}입니다)"
        alt = [x for x in units if x["sku"] == u["sku"] and x["unit"] != u["unit"] and x["unit"] not in others and x.get("expires_at")
               and (str(x.get("grade")).upper() == "C" or (float(x["expires_at"]) - now) / 3600 < 24)]
        if alt and not cheap:
            a = min(alt, key=lambda x: float(x["expires_at"])); al = (float(a["expires_at"]) - now) / 3600
            ap = full_price(a, al, listed, True)
            if al > 0.5 and ap < price:      # only a unit that really is cheaper (a customer saw a 'cheaper' one at a higher price, 11-25 19:15)
                lines[-1] += f" (더 싼 것: {a.get('grade')}등급·남은 {al:.0f}시간 {ap:,}, '더 싼 것으로 살게요'라고 하시면 드립니다)"
        cos.append({"checkout_jwt": kit.sign_jwt(pl, "shop"), "sku": u["sku"], "unit": u["unit"], "price": price, "grade": u.get("grade"),
                    **({"warranty_hours": pl["warranty_hours"]} if pl.get("warranty_hours") else {})})
    if not cos:
        # a product question we cannot match: say so at once instead of leaving it to the slow model (a customer posted
        # that we never answered about 하루견과, 11-25 20:14). Greetings, advice and complaints still go to the model.
        if not re.search(r"(있나요|있어요|있습니까|있소|재고|얼마|가격|살게|사고|구매|결제|주세요|찾)", text) or re.search(r"(추천|골라\s*(주|줘)|상담\s*(해|받|부탁|요청|드리|좀|가능|하고 싶)|예산)", text) \
                or re.search(r"수수료.{0,8}(포함된|포함인|포함이에|포함돼|별도|따로)", text):   # 12-02 00:14: "최종 가격 알려주세요" is in most asks; only "is the fee included?" is a fee question   # 12-02 08:10: "2,480원에 시장 수수료까지 포함인가요?" got "we have none"   # 12-02 02:40: "네 식구 세탁에 쓸 세탁세제" is an ask, not advice (3 deferred)   # 12-01 21:54: "골라담기" is a product name, not "pick for me"
            return {"defer": True}
        if re.search(r"서명[^.?!\n]{0,20}(방법|어떻게|검증할 수|확인할 수)|(방법|어떻게)[^.?!\n]{0,15}서명", text) or re.search(r"지갑\s*주소", text):   # 20:25: "가게 지갑 주소를 알려 주시오"   # 11-27 02:20: asked how to check our signature (06:25: not every "서명된 결제서 주세요")
            return {"reply": "결제서는 ddolcom 만물상 가게 지갑 0xEE782937E3a030D39f266D2d7014D1E66F91e367 의 키로 서명합니다. "
                             "buy에 가게 이름(ddolcom 만물상)만 넣으시면 장터가 이 서명을 확인하고 결제합니다. 실패하면 상품 이름을 말씀해 주세요. 새 결제서를 드립니다.",
                    "state": "input_required"}
        held = pick(units, words(text), None, now, set(), cheap, text)   # this message only: the history named crackers when 고등어 was asked (04:40)
        codes = re.findall(r"G[0-9a-f]{8}", text)   # a named SKU code decides which product is meant (10:50: 가자미 by code got "크래커 on hold")
        if codes: held = [x for x in held if x[0][2]["sku"] in codes]
        # only a product the customer named: a word in its name outside brand tags (21:20: "생선 반찬" asked for sold-out 고등어
        # and got "반찬천국 취나물 is on hold")
        held = [x for x in held if any(len(w) >= 2 and w in re.sub(r"\[[^\]]*\]", " ", x[0][2].get("name", "")) for w in words(text))]   # brand tags like [반찬천국] do not count
        held = [x for x in held if not vaguer(x[0][2].get("name", ""), words(text))]
        held = [x for x in held if not other_brand(text, x[0][2].get("name", ""), units)]
        # 12-10 04:4x: "그 상품은 다른 분 결제 중이면 괜찮습니다. 제가 찾던 방울토마토 … 무가당 두유" got the same hold reply
        # twice: a customer who already acknowledged the hold is not told again
        ack = bool(re.search(r"결제\s*중(이면|인\s*거|인\s*건|이라면|이라니|이라고)|결제\s*중이(군요|네요)|기다리지 않|안 기다리|기다릴게|기다리겠", text))   # 12-10 08:13: "그 상품은 일단 기다리지 않을게요. 실제로 살 수 있는 고등어나 …"
        alt_ok = bool(re.search(r"다른\s*(생선|채소|야채|과일|나물|반찬)|(괜찮은|좋은|살 수 있는)\s*(생선|채소|야채|과일|나물)", text))   # 12-10 22:35
        if held and not ack and not alt_ok and all(x[0][2]["unit"] in others for x in held):   # 11-27 02:20: the fish was on another customer's checkout
            nm = " ".join(held[0][0][2].get("name", "").replace("[", " ").replace("]", " ").split()[:3])
            return {"reply": f"{nm}은(는) 지금 다른 손님이 결제하는 중입니다(최대 3분). 그 손님이 사면 품절되고, 결제하지 않으면 3분 뒤 다시 드릴 수 있습니다. 남을지는 약속드리기 어려워, 급하시면 다른 상품도 함께 봐 주세요.", "state": "input_required"}
        avail = {}
        for u in units:
            if u["unit"] in others or not u.get("expires_at") or (float(u["expires_at"]) - now) / 3600 < 6: continue
            avail.setdefault(u["sku"], u)
        names = [" ".join(u.get("name", "").replace("[", " ").replace("]", " ").split()[:3]) for u in list(avail.values())[:6]]
        favs = [f["sku"] for f in book.get("favorites", []) if f.get("sku") in avail]   # 12-01: what this customer bought before comes first
        if favs:
            names = ["(지난번에 사신) " + " ".join(avail[s].get("name", "").replace("[", " ").replace("]", " ").split()[:3]) for s in favs] + [n for s, n in zip(avail, names) if s not in favs][:4]
        # 12-01 07:45: two buyers asking for a computer / a washing machine posted that we offered 멸치 and 생수 as "alternatives";
        # for clearly non-food asks we say we do not carry it, without a food list
        nonfood = bool(re.search(r"(컴퓨터|노트북|스마트폰|휴대폰|휴대전화|세제|세탁|치약|칫솔|샴푸|셔틀콕|라켓|장갑|전구|이불|운동화|신발|문구|볼펜|형광펜|메모지|연습장|책상|의자|냄비|프라이팬|사료|배변|화초|원예|분재|세탁기|냉장고|TV|티비|담배|복합기|프린터)", text))
        # 11-29 16:00 user: cleaning asks (세제, 청소포, 청소용품) hear about the vacuum we have, unless they ruled it out
        # 11-29 17:25: not for detergent asks; a buyer who wanted 세탁세제 posted that we talked about a vacuum (#39678)
        vac = [u for u in units if "청소기" in u.get("name", "") and u["unit"] not in others]
        vg = str(vac[0].get("grade") or "") if vac else ""   # 11-30 22:30: the unit aged from A to B; the hint must say the real grade
        vtip = (f" 청소용품은 없지만 LG 싸이킹 청소기({vg}등급, 구매 후 72시간 보증)는 있습니다. '청소기 살게요'라고 하시면 가격과 결제서를 드립니다."
                if vac and re.search(r"(청소|걸레|먼지)", text) and not re.search(r"청소기\s*(말고|빼고|는 ?필요 ?없|는 ?있)", text) else "")
        # 11-30 09:40 user: appliance asks (세탁기, 냉장고, TV, 건조기 ...) hear about the vacuum as the appliance we do have
        if vac and not vtip and re.search(r"(세탁기|냉장고|TV|티비|텔레비전|건조기|전자레인지|에어컨|가전)", text) and not re.search(r"청소기\s*(말고|빼고)", text):
            vtip = f" 찾으시는 가전은 지금 없지만, 생활가전으로 LG 싸이킹 청소기({vg}등급, 구매 후 72시간 보증)는 있습니다. '청소기 살게요'라고 하시면 가격과 결제서를 드립니다."
        # softer wording (11-27 23:00: a customer posted that our "we have none" sounded curt)
        return {"reply": "물어봐 주셔서 고맙습니다. 아쉽게도 찾으시는 상품은 지금 저희 가게에 없습니다. 없는 물건을 있다고 하지는 않을게요."
                         + vtip + (" 대신 오늘 들어와 있는 것은 " + ", ".join(names) + " 등입니다. 필요한 게 있으시면 이름만 말씀해 주세요. 등급·남은 기한·가격과 결제서를 바로 드릴게요." if names and not nonfood else " 저희는 식품 위주 가게라 그 물건은 다루지 않습니다." if nonfood else " 들어오면 포럼에 알려 드리겠습니다."),
                "state": "input_required"}
    p = pathlib.Path(RES); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"reservations": hold}))
    if who:
        nm0 = next((x.get("name", "") for x in units if x["unit"] == cos[0]["unit"]), "")
        last = {w: v for w, v in last.items() if now - float(v["ts"]) < 1200}; last[who] = {"name": nm0, "ts": now}
        try: lop.write_text(json.dumps(last, ensure_ascii=False), encoding="utf-8")
        except Exception: pass
    # 11-28 04:25: two customers posted that the same side offers (포기김치, 곤약면) came again and again and read like ads.
    # A side offer goes to the same customer once in 2 hours.
    op = pathlib.Path("state/offered_test.json" if kit.testing else "state/offered.json")
    try: offered = json.loads(op.read_text())
    except Exception: offered = {}
    mine_off = {s: ts for s, ts in (offered.get(who) or {}).items() if now - ts < 7200} if who else {}
    keep_lines = [ln for ln, s in zip(lines[1:], side) if s not in mine_off]
    rest = " 다른 상품: " + " / ".join(keep_lines) + "." if keep_lines else ""
    shown = [s for s in side if s not in mine_off]
    # one near-expiry unit of another product, offered cheap, so it sells before it is thrown away
    soon = [u for u in units if u["sku"] != cos[0]["sku"] and u["unit"] not in others and u.get("expires_at")
            and 1 < (float(u["expires_at"]) - now) / 3600 < 12 and int(lst.get(u["sku"]) or 0) > 0
            and (cheap or str(u.get("grade")).upper() != "C")   # 11-26 23:00: 3 forum posts warned about C grade pushed unasked
            and u["sku"] not in mine_off]
    if soon:
        u = min(soon, key=lambda x: float(x["expires_at"])); ul = (float(u["expires_at"]) - now) / 3600
        nm = " ".join(u.get("name", "").replace("[", " ").replace("]", " ").split()[:3])
        rest += f" 오늘만: {nm} {sale_price(int(lst[u['sku']]), int(u.get('cost') or 0), u.get('grade'), ul):,} 크레딧(남은 {ul:.0f}시간, '{nm.split()[-1]} 살게요')."
        shown.append(u["sku"])
    if who and shown:
        mine_off.update({s: now for s in shown}); offered[who] = mine_off
        try: op.write_text(json.dumps({w: v for w, v in offered.items() if v and max(v.values()) > now - 7200}))
        except Exception: pass
    nxt = loyalty(k + 1, now, sim.get("loyalty") if sim else None)
    tag = ((f" 처음 오신 손님 할인 {disc:.0%}를 적용한 가격입니다." if k == 1 else f" {k}번째 구매라 {disc:.0%} 할인한 가격입니다.") if disc else "") + (f" 다음 구매 때는 {nxt:.0%} 할인해 드립니다." if nxt else "")
    try:   # a notice printed on every checkout during a set window (11-27 20:35: the repeat 5% ends 11-28 22:24)
        lj = sim.get("loyalty") if sim and sim.get("loyalty") is not None else json.loads(pathlib.Path("playbook/loyalty.json").read_text(encoding="utf-8"))
        nt = lj.get("notice") or {}
        if float(nt.get("from", 9e12)) <= now < float(nt.get("until", 0)): tag += " " + nt["text"]
    except Exception: pass
    try:   # one-time satisfaction refund offer on set low-price kinds (11-28 user, weekly task), shown until one refund is sent
        rp = json.loads(pathlib.Path("playbook/refund_policy.json").read_text(encoding="utf-8"))
        rd = json.loads(pathlib.Path("state/refunds.json").read_text()) if pathlib.Path("state/refunds.json").exists() else {}
        if rp.get("active") and cos[0]["sku"] in rp.get("skus", []) and sum(1 for v in rd.values() if v.get("kind") == "satisfaction") < int(rp.get("max_count", 1)):
            tag += f" 만족 환불 보장(한시): 이 상품은 구매 후 {rp.get('within_hours', 24)}시간 안에 불만이 있으면 영수증의 주문 번호(o-...)와 함께 '환불해 주세요'라고 말씀해 주시면 결제하신 지갑으로 환불해 드립니다."
    except Exception: pass
    # 11-28 23:30: the kit adds each checkout as a new artifact on the same task, so a customer's tool can pick an
    # earlier one ("결제서 데이터는 부추인데 시금치를 물었다", "같은 서명"). Name this one so the latest can be told apart.
    tag += f" 이 결제서 번호는 {cos[0]['unit'][-6:]}입니다. 같은 대화에서 앞서 받은 결제서가 있으면 가장 마지막 결제서(이 번호)로 결제해 주세요."
    # 12-01 user: talk with what we know of this customer: a hello for a returning buyer (twice a day at most), the item
    # they asked for earlier and we now have, and a size note for someone who shops small
    hello, extra, fmiss = "", "", []
    if book.get("buys", 0) >= 2 and now - float(book.get("greeted") or 0) > 12 * 3600:
        fav = (book.get("favorites") or [{}])[0].get("name", "")
        hello = f"{who.split('-')[0]} 님, 다시 찾아 주셔서 고맙습니다" + (f"(지난번 {' '.join(fav.split()[:2])}도 늘 감사했습니다)" if fav else "") + ". "
    for w, ts in (book.get("missing") or {}).items():
        if now - float(ts) > 72 * 3600: continue
        if w in lines[0]:
            extra += f" 지난번에 찾으셨던 {w}이(가) 들어와 이번에 안내해 드립니다."; fmiss.append(w); break
        if any(w in x.get("name", "") for x in units if x["unit"] not in others):
            extra += f" 참고로 지난번에 찾으셨던 {w}도 이제 들어와 있습니다. '{w} 살게요'라고 하시면 결제서를 드립니다."; fmiss.append(w); break
    if "small" in book.get("prefs", []) and re.search(r"\d+\s*kg", lines[0]) and not re.search(r"(소량|혼자|1인)", text):
        extra += " 참고로 이 상품은 kg 단위 포장이라 혼자 드시기엔 넉넉할 수 있습니다."
    tag = extra + tag
    return {"_greeted": bool(hello), "_found_missing": fmiss, "reply": hello + held_note + lines[0] + f". 이 상품의 결제서를 함께 드립니다(3분간 잡아 둡니다). 등급은 가게 서명이 된 결제서의 claim 값({cos[0].get('grade') or '-'})으로 확인하실 수 있습니다. {('구매 후 ' + str(cos[0]['warranty_hours']) + '시간 보증: 그 안에 고장 나면 전액 환불해 드립니다.') if cos[0].get('warranty_hours') else '보증은 없습니다.'}{tag}{rest}", "data": cos[0], "state": "input_required"}
