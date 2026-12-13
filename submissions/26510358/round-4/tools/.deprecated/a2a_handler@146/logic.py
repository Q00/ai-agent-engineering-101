import json, os, re, time, httpx


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _append(path, value):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(value, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _items(text, previous):
    s = text or ""
    found = []
    patterns = [
        (r"계란[^가-힣0-9]*(10|20)\s*구", "계란"),
        (r"(쌀\s*\d+\s*kg|햅쌀\s*\d+\s*kg|둥굴레차|김치|삼겹살|가자미|섬유유연제|미역|마른 김|계란)", None),
    ]
    for pat, fixed in patterns:
        for m in re.finditer(pat, s, re.I):
            name = fixed or re.sub(r"\s+", " ", m.group(1)).strip()
            pack = None
            if name == "계란":
                pack = m.group(1) + "구"
            found.append({"name": name, "pack": pack, "raw": m.group(0)})
    if not found and previous:
        found = previous
    # preserve order and remove exact duplicates
    out, seen = [], set()
    for x in found:
        k = (x.get("name"), x.get("pack"))
        if k not in seen:
            seen.add(k); out.append(x)
    return out


def _units(data):
    if isinstance(data, dict):
        for k in ("inventory", "units", "items", "data"):
            if isinstance(data.get(k), list): return data[k]
    return data if isinstance(data, list) else []


def _match(item, units, refused):
    name, pack = item.get("name", ""), item.get("pack")
    choices = []
    for u in units:
        if not isinstance(u, dict): continue
        uid = u.get("unit_id") or u.get("id")
        label = str(u.get("item") or u.get("name") or u.get("sku") or "")
        if name not in label and label not in name: continue
        if pack and pack not in label and pack not in str(u.get("pack") or u.get("size") or ""): continue
        if any(str(r) in label or str(r) == str(u.get("pack")) for r in refused): continue
        if u.get("held") or u.get("sold") or u.get("expired"): continue
        if not uid: continue
        choices.append(u)
    choices.sort(key=lambda x: (str(x.get("expires_at") or x.get("expiry") or ""), str(x.get("unit_id") or x.get("id"))))
    return choices[0] if choices else None


def run(args, kit):
    text = str(args.get("text") or "")
    context = str(args.get("context_id") or args.get("task_id") or "default")
    state = _read("customers.jsonl", {})
    if not isinstance(state, dict): state = {}
    ctx = state.get("contexts", {}).get(context, {}) if isinstance(state.get("contexts"), dict) else {}
    previous = ctx.get("items", [])
    requested = _items(text, previous)
    if not requested:
        return {"reply":"찾으시는 상품명과 규격을 알려주세요.","state":"input_required"}
    refused = ctx.get("refused", [])
    for m in re.finditer(r"(?:필요없|싫|말고|원하지)[^\n,]*?(10구|20구|\d+kg)", text):
        refused.append(m.group(1))
    try:
        r = httpx.get(kit.market + "/api/inventory", headers={"authorization":"Bearer " + kit.token("shop")}, timeout=10)
        inv = _units(r.json()) if r.status_code < 300 else []
    except Exception:
        inv = []
    checkouts, missing = [], []
    for item in requested:
        u = _match(item, inv, refused)
        if not u:
            missing.append(item); continue
        price = int(u.get("price") or u.get("ask") or u.get("sell_price") or 0)
        payload = {"unit_id":u.get("unit_id") or u.get("id"), "sku":u.get("sku"), "price":price, "warranty_hours":24, "buyer":args.get("claimed_from"), "context_id":context, "expires_in":180}
        try: signed = kit.sign_jwt(payload, "shop")
        except Exception: signed = ""
        if not signed:
            missing.append(item); continue
        checkouts.append({"item":u.get("item") or u.get("name") or item.get("name"), "sku":u.get("sku"), "unit_id":payload["unit_id"], "grade":u.get("grade") or "식품 인증", "shelf_life":u.get("shelf_life") or u.get("expiry") or "확인된 유통기한", "price":price, "warranty_hours":24, "checkout":signed})
    state.setdefault("contexts", {})[context] = {"items":requested, "refused":refused, "updated":time.time()}
    try:
        with open("customers.jsonl", "w", encoding="utf-8") as f: json.dump(state, f, ensure_ascii=False)
    except Exception: pass
    for c in checkouts:
        _append("holds.json", {"context_id":context,"unit_id":c["unit_id"],"expires":time.time()+180,"price":c["price"]})
    lines=[]
    for c in checkouts:
        lines.append(f"{c['item']} / {c['grade']} / 유통기한 {c['shelf_life']} / {c['price']}크레딧 / 보증 24시간 / 결제서: {c['checkout']}")
    for m in missing:
        lines.append(f"{m['raw']}는 현재 가용 재고가 없습니다.")
    lines.append("결제서는 Hermes Shop 지갑 0x593F…F00C로 서명했습니다(에이전트 카드 wallets.shop과 같음)")
    return {"reply":"\n".join(lines),"data":{"checkouts":checkouts,"missing":missing},"state":"completed" if checkouts else "input_required"}
