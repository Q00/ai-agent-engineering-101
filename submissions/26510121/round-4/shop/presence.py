"""Public shop descriptions, truthful forum drafts and weak demand hints."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
import sqlite3

from .aftercare import SUPPORT_REQUEST, support_acknowledgement
from .policy import match_catalog, normalize
from .store import Store, json_text

WANTED = ("구해요", "구합니다", "찾아요", "찾습니다", "필요해요", "있나요", "살수있나요")
UNFILLED = ("못샀", "못구했", "못찾았", "구하지못", "구매하지못", "품절이라", "품절이어서")
WITHDRAWN = ("구했어요", "구했습니다", "샀어요", "샀습니다", "구매완료", "필요없", "판매합니다", "팔아요")
SHOP_INTRO = "안녕하세요, seochanit입니다. 매일 먹는 식품을 정가보다 약 28% 싸게 팝니다."
PUBLIC_CARD_NAME = "seochanit"
SHOP_CONTACT = ("상품명이나 SKU를 보내시면 첫 답에 등급·소비기한·가격과 바로 결제되는 결제서를 함께 드립니다"
                "(buy에는 가게 이름 seochanit만). 다시 찾아 주시면 단골 할인 3%.")
SHOP_SUPPORT = "결제 후 문제가 생기면 같은 대화에서 원래 거래를 확인해 드립니다."
SHOP_CARD_SKILLS = [
    {"id": "stock-quote", "name": "재고·가격 확인", "description": "상품명이나 SKU로 재고, 등급, 한 묶음 가격과 소비기한을 안내합니다.",
     "tags": ["inventory", "price", "sku"], "examples": ["새청무 쌀 5kg B등급 한 묶음 가격과 소비기한을 알려주세요."]},
    {"id": "stock-checkout", "name": "구매 조건 확인 및 결제서", "description": "첫 답에 등급·기한·가격과 함께 서명된 결제서를 드립니다. 다시 오신 분은 3% 할인합니다.",
     "tags": ["checkout", "a2a"], "examples": ["이 가격으로 결제서를 보내주세요."]},
    {"id": "order-support", "name": "주문 사후 확인", "description": "지급·품질 문제가 생기면 같은 대화에서 원래 주문을 확인합니다.",
     "tags": ["order", "support"], "examples": ["이 주문의 정산 상태를 확인해 주세요."]},
]
EXPLICIT_SALE = re.compile(r"수락|구매할게|살게|주문할게|결제|진행해|확정|깎아|할인|보증|제외|말고")
SKU_CODE = re.compile(r"\bG[0-9a-f]{8}\b", re.IGNORECASE)
SHOPPING_QUESTION = re.compile(r"재고|판매|품절|있나요|있어요|얼마|가격|팔아요|구할 수")
GENERAL_STOCK = re.compile(r"(?:(?:안녕하세요|지금|현재|가게|상품|판매|가능한|가능|품목|남은|재고|품절|확인|알려|주세요|무엇|뭐|있나요|있어요|은|는|이|가))*")
KST = timezone(timedelta(hours=9))
PRESENCE_DB = Path(__file__).resolve().parent.parent / ".runtime/negotiation/state.sqlite3"
FOCUS_MAX_AGE = 15 * 60
CORE_STOCK = ("계란", "두부", "고등어", "쌈채소", "시금치", "취나물")


@dataclass(frozen=True)
class ForumHint:
    post_id: int
    sku: str
    observed_at: int


def forum_request_status(query):
    """Return whether a normalized public post opens or closes a request."""
    without_negative = re.sub(r"못(?:샀어요|샀습니다|구했어요|구했습니다)", "", query)
    if any(word in without_negative for word in WITHDRAWN):
        return False
    return True if any(word in query for word in WANTED + UNFILLED) else None


def demand_hints(posts, catalog, *, round_number, now, max_age=1200, limit=5):
    """Accept explicit product requests from the public buyer feed only."""
    if max_age <= 0 or limit <= 0:
        return ()
    catalog = tuple(catalog)
    recent = {}
    for post in posts:
        ident, ts = post.get("id"), post.get("ts")
        author = post.get("author")
        if (post.get("role") != "buyer" or post.get("round") != round_number or type(ident) is not int
                or type(ts) not in {int, float} or not 0 <= now - ts <= max_age
                or not isinstance(post.get("text"), str) or not isinstance(author, str) or not author):
            continue
        query = normalize(post["text"][:2000])
        pending = forum_request_status(query)
        if pending is None:
            continue
        matches = match_catalog(query, catalog)
        if len(matches) != 1:
            continue
        key = (author, matches[0])
        hint = ForumHint(ident, matches[0], int(ts))
        current = recent.get(key)
        if current is None or (hint.observed_at, hint.post_id) > (current[0].observed_at, current[0].post_id):
            recent[key] = (hint, pending)
    wanted = (hint for hint, pending in recent.values() if pending)
    return tuple(sorted(wanted, key=lambda row: (-row.observed_at, -row.post_id))[:min(limit, 10)])


@dataclass(frozen=True)
class PublicItem:
    sku: str
    name: str
    quantity: int
    observed_at: int
    valid_until: int
    inventory_ref: str
    price: int | None = None
    grade: str | None = None


def current_items(items, now, *, priority_skus=(), limit=3):
    found = {}
    for item in items:
        if (
            not item.inventory_ref or not item.sku.isalnum() or not item.name.strip()
            or type(item.quantity) is not int or item.quantity <= 0
            or not 0 <= now - item.observed_at <= 30 or now >= item.valid_until
        ):
            continue
        if item.sku in found and found[item.sku] != item:
            raise ValueError("conflicting public stock for SKU")
        found[item.sku] = item
    return tuple(sorted(found.values(), key=lambda row: (row.sku not in priority_skus, -row.quantity, row.sku))[:limit])


def _labels(items):
    return [f'{" ".join(row.name.split())[:100]} ({row.sku})' for row in items]


VILLAGE_TOP = 3
VILLAGE_MIN_WEIGHT = 0.08


def village_first(items, needs=None):
    """SKUs we hold whose names match what the village is thinking of buying most right now (the dashboard's needs
    signal, heaviest category first), so the card's first line answers the commonest current want."""
    if needs is None:
        from . import live
        needs = live.needs()
    ranked = sorted(((row.get("weight") or 0, row.get("words") or ()) for row in needs.values() if isinstance(row, dict)),
                    key=lambda pair: -pair[0])
    out = []
    for weight, words in ranked[:VILLAGE_TOP]:
        if weight < VILLAGE_MIN_WEIGHT:
            break
        words = [w.strip() for w in words if isinstance(w, str) and len(w.strip()) >= 2]
        out.extend(item.sku for item in items if any(w in item.name for w in words))
    return tuple(dict.fromkeys(out))


def card_description(items, now, *, active_prices=(), demand_skus=None, needs=None, sold=None):
    items = tuple(items)
    active_prices = tuple(offer for offer in active_prices if type(offer["price"]) is int and offer["price"] > 0
                          and offer["grade"] in ("A", "B", "C") and now < offer["valid_until"] < 4_102_444_800)
    if demand_skus is None:
        demand_skus = tuple(item.sku for label in CORE_STOCK for item in items if label in item.name)
        if PRESENCE_DB.is_file():
            try:
                rows = Store(PRESENCE_DB).memory("4", "public_demand_focus", now, FOCUS_MAX_AGE, limit=1)
                if rows:
                    demand_skus = (*rows[0]["body"].get("skus", ()), *demand_skus)
            except (OSError, sqlite3.OperationalError):
                pass
    if sold is None:
        from . import live
        sold = live.own_sold()
    sold = {sku: n for sku, n in (sold or {}).items() if type(n) is int and n > 0}
    # 12/9: the card led with 칫솔꽂이·교정용 버블치약·휴지통·탈취제 (village need 생활용품, none sold in days); 치약·칫솔
    # asks rose from 1% to 14-18% of messages, all answered "재고 없음", while 쌀·크리넥스·사과 (5-10 a day) were not
    # on it. What we sold in the last 24 h comes first, and an item we did not sell is left off while any did sell.
    sellers = sorted(sold, key=lambda sku: (-sold[sku], sku))
    priority = dict.fromkeys([*sellers, *village_first(items, needs), *(offer["sku"] for offer in active_prices),
                              *demand_skus])
    order = {sku: index for index, sku in enumerate(priority)}
    valid = current_items(items, now, priority_skus=priority, limit=max(6, len(priority)))
    if any(item.sku in sold for item in valid):
        valid = tuple(item for item in valid if item.sku in sold)
    items = tuple(sorted(valid, key=lambda item: order.get(item.sku, len(order)))[:6])
    available = _labels(items)
    details = " 판매 확인 품목 " + ", ".join(available) + "." if available else ""
    valid_skus = {item.sku for item in items}
    promotions, quotes = [], []
    for offer in active_prices:
        if offer["sku"] in valid_skus:
            end = datetime.fromtimestamp(offer["valid_until"], KST).strftime("%m-%d %H:%M KST")
            if offer.get("retail"):
                quotes.append(f"{offer['sku']} {offer['grade']}등급 묶음당 {offer['price']:,} credits")
            else:
                promotions.append(f"{offer['sku']} {offer['grade']}등급 묶음당 {offer['price']:,} credits · {end}까지")
    discount = ("현재 할인 " + ", ".join(promotions[:5]) + ". ") if promotions else ""
    quote = (" 지금 가격 " + ", ".join(quotes[:6]) + ".") if quotes else ""
    intro = SHOP_INTRO.replace("seochanit", PUBLIC_CARD_NAME, 1)
    return discount + intro + details + quote + " " + " ".join((SHOP_CONTACT, SHOP_SUPPORT))


def availability_reply(body, text, now, *, reserved_units=(), live_prices=None, unit_prices=None):
    """Use the official inventory unit rows to answer simple A2A availability questions."""
    if not isinstance(text, str) or not text.strip():
        return {"defer": True}
    if SUPPORT_REQUEST.search(text):
        return support_acknowledgement(text) or {"defer": True}
    if EXPLICIT_SALE.search(text):
        return {"defer": True}
    asked = {code.casefold() for code in SKU_CODE.findall(text)}
    if not asked and not SHOPPING_QUESTION.search(text):
        return {"defer": True}
    if not isinstance(body, dict) or body.get("round") != 4 or not isinstance(body.get("units"), list):
        return {"reply": "잠시 후 재고를 다시 확인해 주세요.", "state": "input_required"}
    if not asked and not GENERAL_STOCK.fullmatch(normalize(text)):
        query = normalize(text)
        for row in body["units"]:
            if isinstance(row, dict) and isinstance(row.get("sku"), str) and isinstance(row.get("name"), str):
                if any(part in query for part in re.findall(r"[가-힣]{3,}", row["name"])):
                    asked.add(row["sku"].casefold())
        if len(asked) != 1:
            return {"defer": True}  # Ask about the intended product rather than listing unrelated stock.
    reserved, seen, groups = set(reserved_units), set(), {}
    for row in body["units"]:
        if not isinstance(row, dict):
            continue
        unit, sku = row.get("unit"), row.get("sku")
        if not isinstance(unit, str) or not unit or unit in reserved or unit in seen or not isinstance(sku, str):
            continue
        if asked and sku.casefold() not in asked:
            continue
        expiry, grade, price = row.get("expires_at"), row.get("grade"), row.get("list_price")
        if (expiry is not None and (type(expiry) not in (float, int) or not now < expiry < 4_102_444_800)
                or grade not in {"A", "B", "C"} or type(price) is not int or price < 1):
            continue
        seen.add(unit)
        offer = (unit_prices or {}).get(unit, (live_prices or {}).get(sku))
        offer = offer if type(offer) is int and 0 < offer < price else None
        key = sku, str(row.get("name") or sku)[:100], grade, price, offer
        count, earliest = groups.get(key, (0, None))
        if expiry is not None:
            earliest = expiry if earliest is None else min(earliest, expiry)
        groups[key] = count + 1, earliest
    if not groups:
        return {"reply": "현재 요청하신 조건으로 판매 가능한 재고가 없습니다. 필요한 수량과 시각, 예산을 "
                         "알려주시면 대체 상품이나 다음 입고 가능 시각을 확인하겠습니다.", "state": "input_required"}
    lines = []
    for (sku, name, grade, price, offer), (qty, earliest) in list(groups.items())[:5]:
        end = datetime.fromtimestamp(earliest, KST).strftime("%Y-%m-%d %H:%M KST") if earliest is not None else "해당 없음"
        price_text = f"기준가 {price} credits"
        if type(offer) is int and 0 < offer < price:
            price_text = f"할인가 {offer} credits (기준가 {price})"
        lines.append(f"{name} ({sku}) {qty}개, {grade}등급, {price_text}, 가장 빠른 유통기한 {end}")
    return {"reply": "\n".join(lines) + "\n원하시는 수량과 필요한 시각을 알려주세요.", "state": "input_required"}


def forum_draft(items, now, *, a2a_ready, previous_fingerprint=None, last_published_at=None):
    """Prepare a draft for the operator, without sending a market request."""
    stock = current_items(items, now)
    if not a2a_ready or not stock or (last_published_at is not None and now - last_published_at < 300):
        return None
    # Fingerprint substantive change only. Routine refreshes must not generate duplicate posts.
    labels = _labels(stock)
    signature = sorted((label, row.price, row.grade) for label, row in zip(labels, stock))
    fingerprint = hashlib.sha256(json_text(signature).encode("utf-8")).hexdigest()
    if fingerprint == previous_fingerprint:
        return None
    lines = []
    for label, row in zip(labels, stock):
        details = [f"현재 {row.quantity}개"]
        if type(row.price) is int and row.price > 0:
            details.append(f"기준가 {row.price:,} credits")
        if row.grade in {"A", "B", "C"}:
            details.append(f"{row.grade}등급")
        lines.append(f"{label} · " + " · ".join(details))
    return {
        "text": SHOP_INTRO + "\n- " + "\n- ".join(lines) + "\n" + SHOP_CONTACT + " " + SHOP_SUPPORT,
        "fingerprint": fingerprint,
        "expires_at": min(min(row.valid_until, row.observed_at + 30) for row in stock),
        "inventory_refs": list(dict.fromkeys(row.inventory_ref for row in stock)),
    }
