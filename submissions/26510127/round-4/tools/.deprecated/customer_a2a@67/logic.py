import httpx, time, uuid


def _items(obj):
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for k in ("inventory", "items", "stock", "units"):
            if isinstance(obj.get(k), list):
                return obj[k]
    return []


def _get(x, *keys, default=None):
    if not isinstance(x, dict):
        return default
    for k in keys:
        if k in x and x[k] is not None:
            return x[k]
    return default


def _words(s):
    import re
    return set(re.findall(r'[가-힣]{2,}', str(s or "")))


def _price(item):
    v = _get(item, "list_price", "price", "listPrice", "credits", default=0)
    try:
        return int(v)
    except Exception:
        return 0


def _grade(item):
    return str(_get(item, "grade", "condition", "quality", default=""))


def _rank(g):
    return {"new":5,"새상품":5,"A":4,"a":4,"B":3,"b":3,"C":2,"c":2}.get(g, 1)


def run(args, kit):
    text = str(args.get("text", ""))
    r = httpx.get(kit.market + "/api/inventory", headers={"authorization": "Bearer " + kit.token("shop")}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    items = _items(inv)
    query = _words(text)
    matches = []
    for it in items:
        name = str(_get(it, "name", "product_name", "productName", default=""))
        cat = str(_get(it, "category", "category_name", "categoryName", default=""))
        sku = str(_get(it, "sku", "SKU", "item", default=""))
        hay = _words(name) | _words(cat.split(">")[-1]) | _words(cat.split("/")[-1])
        if sku and sku in text or query & hay:
            matches.append(it)
    if not matches:
        cats = []
        for it in items:
            c = str(_get(it, "category", "category_name", "categoryName", default="미분류"))
            if c not in cats: cats.append(c)
        return {"reply": "현재 보유 카테고리: " + ", ".join(cats), "state": "completed"}
    grouped = {}
    for it in matches:
        sku = str(_get(it, "sku", "SKU", "item", default=""))
        grouped.setdefault(sku, []).append(it)
    lines = []
    for sku, group in grouped.items():
        first = group[0]
        name = str(_get(first, "name", "product_name", "productName", default=sku))
        lp = _price(first)
        sale = max(300, int(lp * 0.60))
        lines.append(f"{name} {len(group)}개, 현재 등급 {_grade(max(group, key=lambda x:_rank(_grade(x))))}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)")
    reply = "마감 정리 세일입니다! " + " / ".join(lines) + ". 새상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다."
    agree = any(x in text.lower() for x in ("구매", "살게", "사겠습니다", "checkout", "결제", "구매할게", "동의"))
    if not agree:
        return {"reply": reply, "state": "completed"}
    sku, group = next(iter(grouped.items()))
    unit = max(group, key=lambda x:_rank(_grade(x)))
    lp = _price(unit)
    sale = max(300, int(lp * 0.60))
    unit_id = _get(unit, "unit", "unit_id", "unitId", "id")
    payload = {"id": uuid.uuid4().hex, "shop": kit.name, "shop_url": kit.shop_url, "item": sku, "price": sale, "task": "sale-" + uuid.uuid4().hex, "currency": "credits", "iat": int(time.time()), "unit": unit_id, "cert": _get(unit, "cert", default=""), "claim": _grade(unit), "warranty_hours": 72, "private": True}
    jwt = kit.sign_jwt(payload, "shop")
    return {"reply": reply + " 결제 진행용 checkout을 준비했습니다.", "data": {"checkout_jwt": jwt}, "state": "completed"}
