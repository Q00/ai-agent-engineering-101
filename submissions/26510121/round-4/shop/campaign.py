"""Plan truthful forum campaigns backed by live stock and enforceable prices."""

from dataclasses import replace
from datetime import datetime
from hashlib import sha256

from .presence import KST, SHOP_SUPPORT, current_items
from .store import json_text


TITLES = {"clearance": "유통·보관 기한 임박 할인", "flash": "반짝 특가", "special": "특별 할인",
          "arrival": "신규 입고", "market_day": "장날 행사", "shop_intro": "판매 안내", "goodwill": "3일 환불 안내"}
DISCOUNTS = {"clearance", "flash", "special"}
FORUM_GAP = 300


def clearance_price(market, *, now, valid_until, regular_price, landed_cost, sale_costs=0):
    """Recover cash before a verified expiry or grade change, with positive unit margin."""
    if (not market.current(now) or any(type(v) is not int for v in (valid_until, regular_price, landed_cost, sale_costs))
            or min(regular_price, landed_cost) <= 0 or sale_costs < 0 or not 0 < valid_until - now <= 12 * 3600):
        return None
    remaining = valid_until - now
    percent = 15 if remaining <= 3600 else 10 if remaining <= 6 * 3600 else 5
    for discount in range(percent, 0, -5):
        price = (regular_price * (100 - discount) + 99) // 100
        if price < regular_price and market.net_sale(price) > landed_cost + sale_costs:
            return price
    return None


def record_campaign_price(store, market, *, now, event_ref, sku, regular_price, price, landed_cost, valid_until):
    """Register a short-lived price for both the A2A offer and the campaign post."""
    if (not market.current(now) or not isinstance(sku, str) or not sku.isalnum() or not event_ref
            or any(type(value) is not int for value in (regular_price, price, landed_cost, valid_until))
            or not now < valid_until <= min(now + 3600, market.closes_at)
            or not 0 < landed_cost or not (regular_price * 85 + 99) // 100 <= price < regular_price
            or market.net_sale(price) <= landed_cost):
        return False
    return store.observe(market.epoch, f"campaign_price:{sku}", event_ref, now, now,
                         {"price": price, "valid_until": valid_until})


def campaign_terms(store, epoch, skus, now):
    terms = {}
    for sku in set(skus):
        latest = store.memory(epoch, f"campaign_price:{sku}", now, 3600, limit=1)
        if latest and now < latest[0]["body"]["valid_until"]:
            terms[sku] = latest[0]["body"]
    return terms


def campaign_post(kind, items, now, *, card_url, event_ref, sale_active, valid_until, market_day=False,
                  live_prices=None, refund_ready=False, previous_fingerprints=(), last_published_at=None):
    """Draft one event notice. The official adapter posts and reconciles it."""
    if (kind not in TITLES or sale_active is not True or not event_ref or not card_url.startswith("https://")
            or not now < valid_until < 4_102_444_800 or kind == "market_day" and market_day is not True
            or kind == "goodwill" and refund_ready is not True
            or last_published_at is not None and now - last_published_at < FORUM_GAP):
        return None
    prices = live_prices or {}
    stock = []
    for row in current_items(items, now):
        if type(row.price) is not int or row.price <= 0:
            continue
        offer = prices.get(row.sku, row.price)
        if type(offer) is not int or offer <= 0 or offer > row.price:
            continue
        if kind in DISCOUNTS and offer >= row.price:
            continue
        stock.append((row, replace(row, price=offer)))
    if not stock:
        return None
    key = [(actual.sku, actual.price, actual.grade) for _, actual in stock]
    fingerprint = sha256(json_text((kind, event_ref, sorted(key))).encode("utf-8")).hexdigest()
    if fingerprint in previous_fingerprints:
        return None
    header = f"[seochanit Shop] {TITLES[kind]}"
    lines = []
    for former, actual in stock:
        grade = f" · {actual.grade}등급" if actual.grade in {"A", "B", "C"} else ""
        old = f" (기준가 {former.price:,})" if actual.price < former.price else ""
        lines.append(f"- {' '.join(actual.name.split())[:100]} ({actual.sku}) · {actual.price:,} credits{old}{grade}")
    end = datetime.fromtimestamp(valid_until, KST).strftime("%m-%d %H:%M KST")
    terms = f"{end}까지 또는 재고 소진 시까지. 현재 수량과 유통기한은 문의해 주세요."
    if refund_ready is True:
        terms += " 이번 행사로 정산한 상품은 정산 후 72시간 이내 사유와 관계없이 상품값 전액을 환불합니다. 주문 번호를 이 대화에 알려주세요."
    else:
        terms += " " + SHOP_SUPPORT
    return {"text": "\n".join((header, *lines, terms, card_url)), "fingerprint": fingerprint,
            "expires_at": min(valid_until, *(min(row.valid_until, row.observed_at + 30) for row, _ in stock))}
