import re

GUIDANCE = "손님 응대: 판매가는 shop_inventory의 items 조회 또는 sales_handler 결과만 사용하세요. 카탈로그는 사입·상품 식별용입니다."

# Expand broad customer vocabulary only in stock_first. Do not turn related
# categories into substitutes (e.g. peanuts candy is not a nut product).
_ALIASES = {
    "돼지고기": r"돼지\s*고기|삼겹살|오겹살|목살|한돈|포크",
    "견과류": r"견과류|견과(?:[/> ]|$)",
    "즉석식품": r"즉석\s*(?:식품|요리|밥|국|죽)|간편식|밀키트|햇반|컵밥|갈비탕|칼국수",
}


def _matches(row, terms, scope):
    name = str(row.get("name", "")).lower()
    category = str(row.get("category", "")).lower()
    text = name + " " + category
    if scope == "catalog":
        return all(term in text for term in terms)
    # A parent like 김치/반찬/즉석요리 must not make every kimchi an instant meal.
    leaf = category.rsplit(">", 1)[-1]
    if any(term in _ALIASES for term in terms) and row.get("kind") != "food":
        return False
    for term in terms:
        if term in _ALIASES:
            if not re.search(_ALIASES[term], name + " " + leaf):
                return False
        elif re.fullmatch(r"\d+(?:\.\d+)?(?:kg|g|ml|l)", term):
            qty, unit = re.fullmatch(r"(\d+(?:\.\d+)?)(kg|g|ml|l)", term).groups()
            if not re.search(r"(?<![\d.])" + re.escape(qty) + r"\s*" + unit + r"(?![a-z])", name):
                return False
        elif term not in text and term != str(row.get("sku", "")).lower():
            return False
    return True


def run(args, kit):
    import httpx

    query = args.get("query")
    q = str(args.get("query", "")).strip().lower()
    if not q:
        return {"ok": False, "error": "query_required"}
    scope = args.get("scope", "stock_first")
    if scope not in ("stock_first", "catalog"):
        return {"ok": False, "error": "invalid_scope"}
    base = kit.market.rstrip("/")
    stock = {}
    if scope == "stock_first":
        try:
            response = httpx.get(base + "/api/shops", timeout=8)
            response.raise_for_status()
            matches = [s.get("stock") for s in response.json()["shops"] if s.get("name") == kit.name]
            if len(matches) != 1 or not isinstance(matches[0], dict):
                raise ValueError("shop inventory unavailable")
            stock = matches[0]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return {"guidance": GUIDANCE, "ok": False, "error": "stock_unavailable", "scope": scope}
    response = httpx.get(base + "/api/catalog", headers={"authorization": "Bearer " + kit.token("shop")}, timeout=20)
    response.raise_for_status()
    rows = response.json()
    if isinstance(rows, dict):
        rows = rows.get("items") or rows.get("data") or []

    terms = q.split()
    hits = []
    for row in rows:
        if not _matches(row, terms, scope):
            continue
        hit = {k: row.get(k) for k in ("sku", "name", "category", "list_price", "kind", "shelf_hours")}
        if scope == "stock_first":
            qty = stock.get(hit["sku"], 0)
            if type(qty) is not int or qty < 0:
                return {"guidance": GUIDANCE, "ok": False, "error": "stock_unavailable", "scope": scope}
            hit.pop("list_price",None)  # Do not surface the catalog price in the customer-facing scope.
            hit.update(in_our_stock=qty > 0, our_stock_count=qty)
        hits.append(hit)
    if scope == "catalog":
        return {"ok": True, "query": query, "matches": hits[:30], "count": len(hits)}
    hits.sort(key=lambda row: not row["in_our_stock"])
    return {"guidance": GUIDANCE, "ok": True, "query": query, "scope": scope, "matches": hits[:30],
            "count": len(hits), "stock_match_count": sum(row["in_our_stock"] for row in hits)}
