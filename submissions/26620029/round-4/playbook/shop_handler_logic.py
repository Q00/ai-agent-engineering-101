import hashlib, json, pathlib, re, time, uuid, httpx
RES, CAT, HOLD = "state/reserved.json", "state/catalog_cache.json", 900
DEFER = ("환불", "고장", "불량", "상했", "썩", "불만", "항의", "돌려", "취소")
SYN = {"달걀": "계란", "에그": "계란", "물": "생수", "알타리": "총각김치", "요구르트": "요거트"}
STOP = set("있어요 있나요 있어 얼마 얼마예요 가격 재고 살게요 주세요 구매 결제 오늘 내일 저녁 아침 점심 정도 혹시 그리고 하나 필요 필요해요 있으면 사장님 안녕하세요 감사합니다 등급 유통기한 남은 언제까지 먹을 거예요".split())

def sale_price(listed, cost, grade, hours, haggle=False):
    if hours is not None and hours < 6:          # about to expire: an expired unit is a total loss, so take part of the cost back
        return max(round(listed * 0.45), round(cost * 0.6), 500)
    if hours is not None and hours < 12:
        return max(round(listed * 0.55), cost + cost // 100 + 210)
    f = 0.65 if hours is not None and hours < 24 else 0.70 if str(grade).upper() == "C" or haggle else 0.78
    return max(round(listed * f), cost + cost // 100 + 210)

def need_hours(t):
    m = re.search(r"(\d+)\s*(일|날)", t)
    if m: return int(m.group(1)) * 24
    for w, h in (("오늘", 6), ("저녁", 6), ("지금", 3), ("내일", 30), ("모레", 54), ("주말", 72), ("사흘", 72), ("일주일", 168)):
        if w in t: return h

def words(t):
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]+", t):
        w = re.sub(r"(은|는|이|가|을|를|도|만|요|랑|하고|으로|로|좀)$", "", w)
        if re.search(r"\d", w): continue                    # "2kg", "300g", "20구" match too many names
        if w in SYN or (len(w) >= 2 and w not in STOP): out.append(SYN.get(w, w))
    return out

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

def pick(units, ws, need, now, hold, cheap=False, text=""):
    by = {}
    for u in units:
        m = u.get("name", "") + " " + u.get("_cat", "")
        s = sum(len(w) for w in ws if w in m)   # longer, more specific words count more; the category ("과자", "빵", "나물") counts too
        if u["sku"] in text: s += 50             # the customer named the SKU code
        left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
        if u["unit"] in hold or not s or (left is not None and left <= 0.5): continue
        by.setdefault(u["sku"], []).append((s, left, u))
    best = []
    for xs in by.values():
        ok = [x for x in xs if need is None or x[1] is None or x[1] >= need]
        if need is None and not cheap:          # no time given: an A or B unit with a day left sells at full 0.78
            good = [x for x in ok if str(x[2].get("grade")).upper() in ("A", "B") and (x[1] is None or x[1] >= 24)]
            ok = good or ok
        fits = bool(ok); pool = list(ok or xs)
        pool.sort(key=lambda x: (-x[0], (x[1] or 1e9) if fits else -(x[1] or 1e9)))
        best.append((pool[0], fits))
    best.sort(key=lambda b: -b[0][0]); return best[:3]

def log(kit, args, out):
    if kit.testing: return out
    try:
        with open("state/handler_log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "from": args.get("claimed_from"), "text": str(args.get("text"))[:300],
                                "defer": bool(out.get("defer")), "reply": str(out.get("reply") or "")[:200],
                                "checkout": bool((out.get("data") or {}).get("checkout_jwt"))}, ensure_ascii=False) + "\n")
    except Exception: pass
    return out

def run(args, kit):
    return log(kit, args, _run(args, kit))

def _run(args, kit):
    text = str(args.get("text") or "").strip()
    hist = " ".join(str(h.get("text", "")) if isinstance(h, dict) else str(h) for h in (args.get("history") or [])[-4:])
    if not text or any(w in text for w in DEFER): return {"defer": True}
    now = float(args.get("_now") or time.time()) if kit.testing else time.time()
    sim = args.get("_sim") if kit.testing else None
    units = sim["units"] if sim else get(kit, "/api/inventory").get("units", [])
    lst, cats = (sim["catalog"], sim.get("cats", {})) if sim else catalog(kit)
    units = [dict(u, _cat=cats.get(u["sku"], "")) for u in units]
    who = str(args.get("claimed_from") or "")
    try: raw = json.loads(pathlib.Path(RES).read_text()).get("reservations", {})
    except Exception: raw = {}
    hold = {u: (v if isinstance(v, list) else [v, ""]) for u, v in raw.items()}
    hold = {u: v for u, v in hold.items() if now - v[0] < HOLD}
    others = {u for u, v in hold.items() if not who or v[1] != who}     # a unit held for this customer is theirs to buy
    need = need_hours(text) or need_hours(hist)
    if "하루" in text and need is None: need = 24
    noc = bool(re.search(r"C\s*등급", text) and re.search(r"(안|않|말|빼|제외|싫)", text))
    if noc: units = [u for u in units if str(u.get("grade")).upper() != "C"]
    cheap = bool(re.search(r"(싼|저렴|할인|떨이)", text) or (re.search(r"C\s*등급", text) and not re.search(r"(안|않|말|빼|제외|싫)", text)))
    found = pick(units, words(text) or words(hist), need, now, others, cheap, text)
    haggle = any(w in text for w in ("깎", "할인", "싸게"))
    lines, cos = [], []
    for (s, left, u), fits in found:
        listed = int(lst.get(u["sku"]) or 0)
        if listed <= 0: continue
        price = sale_price(listed, int(u.get("cost") or 0), u.get("grade"), left, haggle)
        if cos:                                # one checkout per reply: customers copy it by hand or take the first one
            lines.append(f"{u.get('name', u['sku'])[:30]}: {u.get('grade')}등급, {price:,} 크레딧 ('{' '.join(u.get('name', '').replace('[', ' ').replace(']', ' ').split()[:2])} 살게요'라고 하시면 결제서를 드립니다)")
            continue
        pl = {"id": uuid.uuid4().hex[:10], "shop": kit.name, "shop_url": kit.shop_url, "item": u["sku"], "price": price,
              "task": hashlib.sha256(f"{u['unit']}:{now}".encode()).hexdigest()[:10], "currency": "credits",
              "iat": int(now), "unit": u["unit"], "claim": u.get("grade")}
        # no cert: customers copy the JWT by hand, and the certificate made it long enough to break (11-25 07:30)
        hold[u["unit"]] = [now, who]
        hrs = f"{left:.0f}시간" if left is not None else "기한 없음"
        lines.append(f"{u.get('name', u['sku'])[:30]}: {u.get('grade')}등급, 남은 {hrs}{'' if fits or need is None else '(말씀하신 기간보다 짧음)'}, {price:,} 크레딧(정가 {listed:,})")
        alt = [x for x in units if x["sku"] == u["sku"] and x["unit"] != u["unit"] and x["unit"] not in others and x.get("expires_at")
               and (str(x.get("grade")).upper() == "C" or (float(x["expires_at"]) - now) / 3600 < 24)]
        if alt and not cheap:
            a = min(alt, key=lambda x: float(x["expires_at"])); al = (float(a["expires_at"]) - now) / 3600
            if al > 0.5: lines[-1] += f" (더 싼 것: {a.get('grade')}등급·남은 {al:.0f}시간 {sale_price(listed, int(a.get('cost') or 0), a.get('grade'), al):,}, 'C등급 살게요'라고 하시면 드립니다)"
        cos.append({"checkout_jwt": kit.sign_jwt(pl, "shop"), "sku": u["sku"], "unit": u["unit"], "price": price, "grade": u.get("grade")})
    if not cos: return {"defer": True}
    p = pathlib.Path(RES); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"reservations": hold}))
    rest = " 다른 상품: " + " / ".join(lines[1:]) + "." if len(lines) > 1 else ""
    return {"reply": lines[0] + f". 이 상품의 결제서를 함께 드립니다(15분간 잡아 둡니다). 보증은 없습니다.{rest}", "data": cos[0], "state": "input_required"}
