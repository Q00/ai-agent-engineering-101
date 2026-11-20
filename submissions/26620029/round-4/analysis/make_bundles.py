"""Bundle candidates per household segment, built from skus.json stock_first.fast and the persona sample shares.

usage: python3 make_bundles.py out/skus.json personas/demand.json OUT.json
Each slot names a catalog category (two levels) and a pack-size preference; the SKU is the best net_over_cost one in
that category whose name's weight fits (small: under 3 kg or single, large: 5 kg and up or multi-pack). These are
starting suggestions for the agent to offer, not orders: the agent checks live stock, price and the customer first.
"""
import json
import re
import sys

TEMPLATES = {
    "1인": {"title": "혼자 사는 분 한 주 간편 장보기", "slots": [
        ("식품>김치/반찬/즉석요리", "small"), ("식품>김치/반찬/즉석요리", "small"), ("식품>시리얼/곡물/콩류", "small"),
        ("식품>음료", "small")]},
    "부부": {"title": "두 분 주말 밥상", "slots": [
        ("식품>시리얼/곡물/콩류", "large"), ("식품>육류", "any"), ("식품>김치/반찬/즉석요리", "any"),
        ("식품>양념/조미료/소스", "any")]},
    "부부+자녀": {"title": "아이 있는 집 대용량 장보기", "slots": [
        ("식품>시리얼/곡물/콩류", "large"), ("식품>육류", "large"), ("식품>계란/유제품", "any"),
        ("식품>기타 가공식품", "any"), ("식품>빵/제과", "any")]},
    "60+": {"title": "어르신 건강 밥상", "slots": [
        ("식품>시리얼/곡물/콩류", "small"), ("식품>김치/반찬/즉석요리", "any"), ("식품>음료", "any"),
        ("식품>조리/가공 과일/야채/견과류", "any")]},
    "부모동거/다세대": {"title": "식구 많은 집 김치·쌀 넉넉히", "slots": [
        ("식품>시리얼/곡물/콩류", "large"), ("식품>김치/반찬/즉석요리", "large"), ("식품>식용류/지방유지류", "any"),
        ("식품>양념/조미료/소스", "any")]},
}


def weight_kg(name):
    m = re.search(r"(\d+(?:\.\d+)?)\s*kg", name, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+)\s*g\b", name)
    return int(m.group(1)) / 1000 if m else None


def fits(s, size):
    if size == "any":
        return True
    w, multi = weight_kg(s["name"]), bool(re.search(r"x\s*\d+|\d+\s*(개|팩|봉|병|입)", s["name"]))
    if size == "small":
        return (w is not None and w < 3) or (w is None and not multi)
    return (w is not None and w >= 5) or multi


def main():
    skus = json.load(open(sys.argv[1], encoding="utf-8"))["stock_first"]["fast"]
    demand = json.load(open(sys.argv[2], encoding="utf-8"))["segments"]
    bundles = []
    for seg, t in TEMPLATES.items():
        used, items = set(), []
        for category, size in t["slots"]:
            pick = next((s for s in skus if "category" in s and s["category"].startswith(category)
                         and s["sku"] not in used and fits(s, size)), None)
            if pick:
                used.add(pick["sku"])
                items.append({"sku": pick["sku"], "name": pick["name"], "list_price": pick["list_price"],
                              "r3_net_per_sale_after_r4_fee": pick["net_per_sale_after_r4_fee"], "slot": category})
        parts = ["부모동거", "다세대/기타"] if seg == "부모동거/다세대" else [seg]
        share = round(sum(demand.get(x, {}).get("share_of_sample") or 0 for x in parts), 3) or None
        bundles.append({"segment": seg, "title": t["title"], "share_of_customers": share, "items": items,
                        "list_total": sum(i["list_price"] for i in items),
                        "r3_net_total_after_r4_fee": sum(i["r3_net_per_sale_after_r4_fee"] for i in items)})
    out = {"source": "skus.json stock_first.fast (Round 3 ledger 11-15~11-17) and a 2,000-person sample of "
                     "Nemotron-Personas-Korea (NVIDIA, CC BY 4.0)",
           "how_to_use": "Ask the household size and who eats first, then offer the matching bundle as a suggestion. "
                         "Swap items for what is in stock and what the customer says they like. Never press; one "
                         "item is a fine sale. Each unit must still be priced at or above its cost + 1% + 210.",
           "caveat": "Persona food mentions barely differ by segment (fruit/veg, eating out, grains, side dishes lead "
                     "everywhere), so segments mostly decide pack size and quantity, not the category.",
           "bundles": bundles}
    json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for b in bundles:
        print(b["segment"], b["share_of_customers"], b["list_total"], b["r3_net_total_after_r4_fee"],
              [i["name"][:18] for i in b["items"]])


if __name__ == "__main__":
    main()
