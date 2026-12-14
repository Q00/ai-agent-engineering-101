import json
import os
from pathlib import Path
import re

import httpx

NAME = "온종일마트"
BASE = "https://market.ourolabs.ai"
PREFIX = "마감특가·알뜰가 · 간식·우유·간편식 · 가전·가구 | 동네 식료품과 생활가전·가구. "
SUFFIX = "찾는 종류만 말씀하시면 지금 재고의 등급·남은 기한·가격을 알려 드리고, 원하시면 바로 서명 결제서를 드립니다."
KNOWN = {"G831b99a0": "갤럭시 버즈4 프로", "Gee8c9d75": "에어팟 프로 3세대"}
GROUPS = {
    "간식·과자": "간식·과자", "음료": "음료", "반찬": "반찬·김치",
    "간편식": "간편식", "과일": "과일", "채소": "채소", "유제품": "우유·요거트",
    "빵": "빵", "즉석조리식품": "즉석조리식품", "계란·두부": "계란·두부",
    "쌀·잡곡": "쌀·잡곡", "차·커피": "차·커피", "양념·소스": "양념·소스",
    "면·파스타": "면·파스타", "생활용품": "생활용품", "생선·고기": "생선·고기",
}
SAFE_NAME = re.compile(r"[\w가-힣 .·+()/×-]{1,90}")
MONEY = re.compile(r"\d[\d,.]*\s*(?:만|천|백)?\s*(?:원(?!산)|크레딧)|[₩￦]|https?://", re.I)
SKU = re.compile(r"G[0-9a-f]{8}", re.I)


def skill(id, name, description, tags, *examples):
    return dict(id=id, name=name, description=description, tags=tags, examples=list(examples))


SKILLS = [
    skill("category_inventory", "종류별 재고 안내",
          "간식, 우유 소포장, 한 끼 간편식처럼 종류만 말해도 해당 실재고를 최대 5개까지 등급·남은 기한·가격과 함께 안내합니다.",
          ["종류", "재고"], "아이 간식 뭐 있어요?"),
    skill("clearance", "마감특가·C등급 알뜰가", "기한이 짧은 상품과 C등급 상품을 알뜰가로 판매합니다.",
          ["마감특가", "C등급"], "오늘 마감특가 상품 알려 주세요"),
    skill("appliances_furniture", "가전·가구",
          "무선 이어폰 등 가전과 가구를 A등급으로 판매합니다. 지금 재고와 등급을 안내합니다. 보증 조건은 문의 시 안내합니다.",
          ["가전", "가구"], "가전이나 가구 뭐 있어요?", "무선 이어폰 있어요?"),
    skill("instant_checkout", "바로 결제서",
          "상품·등급을 말하면 바로 발급합니다. 등급을 말하지 않으면 남은 기한이 가장 짧은 상품으로 발급합니다.",
          ["결제서", "주문"], "단팥빵 있으면 결제서 주세요"),
    skill("warranty_info", "보증 안내",
          "A등급 비식품: 결제 후 72시간 보증, 그 외 보증 없음. 보증 미포함을 요청하면 A등급 비식품도 보증 없음입니다.",
          ["보증", "결제서"], "이 상품은 보증 포함인가요?"),
    skill("restock_request", "입고 요청 접수",
          "원하는 상품의 입고 희망을 문의할 수 있습니다. 표백제처럼 접수 가능한 품목은 요청을 기록하며, 자동으로 결제하지 않습니다.",
          ["입고", "요청"], "표백제 입고를 요청하고 싶어요."),
    skill("payment_refund_help", "결제·환불 문의",
          "결제 문제나 환불 요청을 접수하고 확인합니다. 자동 환불을 약속하지 않습니다.",
          ["결제", "환불"], "결제에 문제가 생겼어요. 확인해 주세요."),
]


def catalog_rows():
    with Path("app/market-control/shop_catalog.json").open("rb") as f:
        raw = f.read(1_048_577)
    doc = json.loads(raw) if len(raw) <= 1_048_576 else {}
    if doc.get("schema") != 1 or not isinstance(doc.get("rows"), list):
        raise ValueError("catalog unavailable")
    return doc["rows"]


def build(rows, grades):
    groups = {}
    goods = {}
    quick = set()
    for row in rows:
        sku, group = row.get("sku"), row.get("group")
        if sku not in grades:
            continue
        if group in GROUPS:
            groups[group] = GROUPS[group]
        if group == "간편식":
            name = str(row.get("name", ""))
            quick.update(x for x in ("햇반", "갈비탕") if x in name)
        if group in ("가전", "가구") or sku in KNOWN:
            name = KNOWN.get(sku) or str(row.get("name", "")).strip()
            if SAFE_NAME.fullmatch(name) and not MONEY.search(name):
                goods[sku] = name
    for sku, name in KNOWN.items():
        if sku in grades:
            goods.setdefault(sku, name)
    if quick:
        groups["간편식"] += "(" + "·".join(x for x in ("햇반", "갈비탕") if x in quick) + ")"
    if "과일" in groups and "채소" in groups:
        groups["과일"] = "과일·채소"
        del groups["채소"]
    parts = ["보유 상품군: " + ", ".join(groups.values()) + "."] if groups else []
    if goods:
        entries = list(goods.items())
        if all(grades[sku] == {"A"} for sku in goods):
            detail = ", ".join(goods.values()) + ", A등급"
        else:
            detail = ", ".join(name + ("(" + "·".join(sorted(grades[sku])) + "등급)" if grades[sku] else "")
                               for sku, name in entries)
        parts.append("가전·가구(현재: " + detail + ").")
    parts.append(SUFFIX)
    return {"name": NAME, "description": PREFIX + " ".join(parts), "skills": SKILLS}


def write_card(card):
    path = Path("card.json")
    text = json.dumps(card, ensure_ascii=False, indent=2) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    temp = path.with_name("card.json.tmp")
    created = False
    try:
        with temp.open("x", encoding="utf-8", newline="\n") as f:
            created = True
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if created:
            temp.unlink(missing_ok=True)


def run(args, kit):
    if kit.market.rstrip("/") != BASE:
        return {"ok": False, "error": "unsupported market"}
    response = httpx.get(BASE + "/api/inventory", headers={"Authorization": "Bearer " + kit.token("shop")},
                         timeout=8, follow_redirects=False, trust_env=False)
    response.raise_for_status()
    units = response.json().get("units")
    if not isinstance(units, list):
        raise ValueError("inventory unavailable")
    grades = {}
    for unit in units:
        if not isinstance(unit, dict):
            continue
        sku, grade = unit.get("sku"), unit.get("grade")
        if isinstance(sku, str) and SKU.fullmatch(sku) and not unit.get("expired") and not unit.get("is_expired"):
            found = grades.setdefault(sku, set())
            if grade in ("A", "B", "C"):
                found.add(grade)
    card = build(catalog_rows(), grades)
    write_card(card)
    return {"ok": True, "skills": len(SKILLS), "sku_count": len(grades)}
