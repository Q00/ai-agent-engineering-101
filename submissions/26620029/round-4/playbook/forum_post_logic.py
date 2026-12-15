# forum_post: one post from real data. Prices come from shop_handler_logic.sale_price, so the post shows the price the
# checkout will carry. One line per SKU (count, grade, hours left of the soonest unit). Our own ledger seqs only.
import json, pathlib, time, httpx
SHOP, REC = "ddolcom 만물상", "state/forum_post.json"
TOPICS = ["오늘 진열", "곧 기한이 다 되어 싸게 드리는 것", "새로 들어온 것", "판매 기록", "장보기 상담"]

def run(args, kit):
    g = {"__name__": "sh"}
    exec(compile(pathlib.Path("playbook/shop_handler_logic.py").read_text(encoding="utf-8"), "shop_handler_logic.py", "exec"), g)
    sim = args.get("_sim") if kit.testing else None
    now = float(args.get("_now") or time.time()) if kit.testing else time.time()
    h = {"authorization": "Bearer " + kit.token("shop")}
    # replies the person asked for go first, one per call (playbook/forum_replies.json; done ones in state/forum_replies_done.json)
    rpath = args.get("_replies") if kit.testing and args.get("_replies") else "playbook/forum_replies.json"
    try: todo = json.loads(pathlib.Path(rpath).read_text(encoding="utf-8"))
    except Exception: todo = []
    dp = pathlib.Path("state/forum_replies_test.json" if kit.testing else "state/forum_replies_done.json")
    try: done = json.loads(dp.read_text())
    except Exception: done = {}
    for x in todo:
        key = str(x.get("thread")) + ":" + x["text"][:40]
        if key in done: continue
        if sim: return {"posted": False, "reply_to": x.get("thread"), "text": x["text"]}
        r = httpx.post(kit.market + "/api/forum", headers=h, json={"text": x["text"][:1900], "thread": x.get("thread"), "refs": []}, timeout=20)
        if r.status_code == 429: return {"posted": False, "wait": r.json().get("wait"), "pending_reply": x.get("thread")}
        r.raise_for_status()
        j = r.json(); post = j.get("post") if isinstance(j, dict) else j
        done[key] = post.get("id") if isinstance(post, dict) else post
        dp.parent.mkdir(parents=True, exist_ok=True); dp.write_text(json.dumps(done))
        return {"posted": True, "reply_to": x.get("thread"), "id": done[key]}
    units = sim["units"] if sim else httpx.get(kit.market + "/api/inventory", headers=h, timeout=20).json().get("units", [])
    if not sim:   # a snapshot for the person's checks: the agent's own tool output is cut short
        try:
            pathlib.Path("state").mkdir(exist_ok=True)
            pathlib.Path("state/inventory_snapshot.json").write_text(json.dumps({"ts": now, "units": [{k: u.get(k) for k in ("unit", "sku", "name", "grade", "cost", "expires_at", "supplied_at")} for u in units]}, ensure_ascii=False))
        except Exception: pass
    if not units: return {"posted": False, "why": "no stock"}
    lst = sim["catalog"] if sim else g["catalog"](kit)[0]          # catalog() returns (list prices, categories) since 07:58
    led = sim.get("ledger", []) if sim else httpx.get(kit.market + "/api/ledger", params={"after": -500}, timeout=30).json()
    mine = [e for e in led if e["kind"] == "settle" and e["data"].get("shop") == kit.shop_url]   # our sales only: supply rows show our cost
    p = pathlib.Path(REC)
    try: st = json.loads(p.read_text())
    except Exception: st = {}
    i = int(st.get("i", 0)) if isinstance(st, dict) else 0
    by = {}
    for u in units:
        left = (float(u["expires_at"]) - now) / 3600 if u.get("expires_at") else None
        if left is not None and left <= 0.5: continue
        b = by.setdefault(u["sku"], {"n": 0, "u": u, "left": left, "g": {}})
        b["n"] += 1
        if left is not None and (b["left"] is None or left < b["left"]): b["u"], b["left"] = u, left
        gk = str(u.get("grade")).upper()
        if gk not in b["g"] or (left is not None and b["g"][gk][1] is not None and left < b["g"][gk][1]): b["g"][gk] = (u, left)
    med = sim.get("market", {}) if sim else g["market_prices"](kit)
    tsale = g["timesale"](now, sim.get("timesale") if sim else None)
    rows = []
    for sku, b in by.items():
        listed = int(lst.get(sku) or 0)
        if listed <= 0: continue
        u = b["u"]; price = g["sale_price"](listed, int(u.get("cost") or 0), u.get("grade"), b["left"])
        if med.get(sku):   # the same market cap the checkout uses, so the post shows the checkout's price
            c0 = int(u.get("cost") or 0); price = max(min(price, int(med[sku] * 0.98)), min(price, c0 + c0 // 100 + 210))
            # 12-09 01:46: the post said 고등어 5,940 and four checkouts were 6,081-6,162: the checkout's 6-24 h A/B step
            # (up to 0.97 of the market median, never above 0.82 of list) was missing here
            if b["left"] is not None and 6 <= b["left"] < 24 and str(u.get("grade")).upper() in ("A", "B"):
                price = max(price, min(int(med[sku] * 0.97), int(listed * 0.82)))
        price = g["aged"](u, price, now)
        price = g["clearance"](u, price, now, sim.get("clearance") if sim else None, listed, med.get(sku))
        if sku in tsale: price = min(price, int(tsale[sku]))
        name = " ".join(u.get("name", sku).replace("[", " ").replace("]", " ").split()[:4])
        # 11-26 23:55: one price per grade on the line. A customer saw the C unit's 1,811 for 고등어 and got a B checkout at 6,307
        parts = []
        for gk in sorted(b["g"]):
            gu, gl = b["g"][gk]
            gp = g["sale_price"](listed, int(gu.get("cost") or 0), gu.get("grade"), gl)
            if med.get(sku):
                c1 = int(gu.get("cost") or 0); gp = max(min(gp, int(med[sku] * 0.98)), min(gp, c1 + c1 // 100 + 210))
                if gl is not None and 6 <= gl < 24 and gk in ("A", "B"): gp = max(gp, min(int(med[sku] * 0.97), int(listed * 0.82)))   # same step as the checkout
            gp = g["aged"](gu, gp, now)
            gp = g["clearance"](gu, gp, now, sim.get("clearance") if sim else None, listed, med.get(sku))
            if sku in tsale: gp = min(gp, int(tsale[sku]))
            parts.append(f"{gk}등급 " + (f"{gl:.0f}시간 남음 " if gl is not None else "") + f"{gp:,}")
        rows.append((b["left"] if b["left"] is not None else 1e9, f"{name}(SKU {sku}) {b['n']}개 " + " · ".join(parts), sku))
    topic = TOPICS[i % len(TOPICS)]
    if i % 2 == 0 and any(r[0] < 12 for r in rows): topic = TOPICS[1]      # every other post leads with what expires soon
    try: kp = set(json.loads(pathlib.Path("playbook/r4_candidates.json").read_text(encoding="utf-8")).get("keep", {}))
    except Exception: kp = set()
    # 11-27 09:45: lead with the best sellers we have, then by time left (the "곧 기한" topic keeps time order)
    rows.sort(key=lambda r: r[0]) if topic.startswith("곧") else rows.sort(key=lambda r: (0 if r[2] in kp else 1, r[0]))
    pick = [r[1] for r in rows if r[0] < 24] if topic.startswith("곧") else [r[1] for r in rows]
    if not pick: pick, topic = [r[1] for r in rows], TOPICS[0]
    # featured items go into every post (11-28 22:40 user: the vacuum in every ad)
    try: feat = json.loads(pathlib.Path("playbook/r4_candidates.json").read_text(encoding="utf-8")).get("featured", [])
    except Exception: feat = []
    if sim and sim.get("featured") is not None: feat = sim["featured"]
    fl = ["[추천·구매 후 72시간 보증, 고장 나면 전액 환불] " + r[1] for r in rows if r[2] in feat]   # 11-29 16:00 user: clearer ad
    pick = [x for x in pick if not any(f.endswith(x) for f in fl)]
    head = (" · ".join(fl) + " ★ ") if fl else ""   # 11-30 10:00 user: the featured item leads the post, before the food list
    # no refs: the forum expands a ref into the whole ledger row, buyer name included. The seq in the text can be checked.
    refs, sold = [], ""
    if topic == "판매 기록" and mine:
        sold = " 최근 판매(장부 번호로 확인할 수 있습니다): " + ", ".join(f"#{e['seq']} {' '.join(str(e['data'].get('name', ''))[:24].split()[:3])} {int(e['data'].get('amount', 0)):,}" for e in mine[-5:]) + "."
    try:   # the event ad runs until the event ends, then the plain one (11-27 20:25)
        lj = json.loads(pathlib.Path("playbook/loyalty.json").read_text(encoding="utf-8"))
        ad = " " + (lj["ad"] if now < float((lj.get("event") or {}).get("until", 0)) or not lj.get("ad_after") else lj["ad_after"])
        for x in lj.get("ads", []):    # timed ads, the last one whose start has passed wins (11-27 20:35)
            if now >= float(x.get("from", 9e12)): ad = " " + x["text"]
    except Exception: ad = ""
    try:   # the one-time satisfaction refund offer rides every post until one refund goes out (11-29 04:00)
        rp = json.loads(pathlib.Path("playbook/refund_policy.json").read_text(encoding="utf-8"))
        rd = json.loads(pathlib.Path("state/refunds.json").read_text()) if pathlib.Path("state/refunds.json").exists() else {}
        if rp.get("active") and sum(1 for v in rd.values() if v.get("kind") == "satisfaction") < int(rp.get("max_count", 1)):
            ad += " [한시 만족 환불] 취나물·둥굴레차·콩나물·알새우칩은 구매 후 24시간 안에 불만이 있으면 주문 번호(o-...)와 함께 '환불해 주세요'라고 말씀해 주세요. 결제하신 지갑으로 환불해 드립니다(선착순, 예고 없이 끝날 수 있음)."
    except Exception: pass
    text = head + f"[ddolcom 만물상] {topic}: " + "; ".join(pick[:10]) + "." + sold + ad + " 상품명이나 SKU로 물어보시고, 결제할 때는 buy에 가게 이름(ddolcom 만물상)만 넣으시면 받은 결제서로 바로 됩니다. 가격은 크레딧, 정가보다 쌉니다. 기한이 가까운 상품은 시간마다 값이 내려가므로 최종 가격은 결제서에 적힌 금액입니다. 상품 이름을 말씀하시면 바로 결제서를 드립니다. 몇 식구인지, 언제까지 드실지 말씀하시면 맞는 것으로 골라 드립니다."
    if isinstance(st, dict) and text == st.get("last"):
        # 12-01 12:15: the topic only moved on after a post, so an unchanged shelf gave the same text for 30+ min and nothing
        # was posted; move to the next topic so the next call writes something different
        if not sim: p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"i": i + 1, "last": text}, ensure_ascii=False))
        return {"posted": False, "why": "same as the last post; next topic next time"}
    if sim: return {"posted": False, "text": text, "refs": refs}
    r = httpx.post(kit.market + "/api/forum", headers=h, json={"text": text[:1900], "refs": refs}, timeout=20)
    if r.status_code == 429: return {"posted": False, "wait": r.json().get("wait")}
    r.raise_for_status()
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({"i": i + 1, "last": text}, ensure_ascii=False))
    j = r.json(); post = j.get("post") if isinstance(j, dict) else j
    return {"posted": True, "id": post.get("id") if isinstance(post, dict) else post, "text": text[:200]}   # the forum answers {"post": <id>}
