"""Plan truthful forum campaigns backed by live stock and enforceable prices."""

from dataclasses import replace
from datetime import datetime
from hashlib import sha256
import re

from .presence import KST, SHOP_SUPPORT, current_items
from .store import json_text


TITLES = {"clearance": "유통·보관 기한 임박 할인", "flash": "반짝 특가", "special": "특별 할인",
          "arrival": "신규 입고", "market_day": "장날 행사", "shop_intro": "판매 안내", "goodwill": "3일 환불 안내"}
DISCOUNTS = {"clearance", "flash", "special"}
FORUM_GAP = 300
PACK_COUNT = re.compile(r"(?:\s*[×xX*]\s*)?\d+\s*(?:개입|박스|묶음|세트|팩|병|봉|포|개|입)\b")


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


def _campaign_price_allowed(price, regular, comparison, *, assortment=False):
    if type(regular) is not int or not 0 < price < regular:
        return False
    if comparison is None:
        return (regular * 85 + 99) // 100 <= price
    if (not isinstance(comparison, dict) or comparison.get("grade") not in ("A", "B", "C")
            or type(comparison.get("sample")) is not int or comparison["sample"] < 3
            or type(comparison.get("sellers")) is not int or comparison["sellers"] < 2):
        return False
    ceiling = comparison.get("median" if assortment else "lowest")
    return type(ceiling) is int and (price <= ceiling if assortment else price < ceiling)


def record_campaign_price(store, market, *, now, event_ref, sku, regular_price, price, landed_cost, valid_until,
                          unit_ids=(), comparison=None, unit_costs=None):
    """Register a short-lived price for both the A2A offer and the campaign post."""
    if (not market.current(now) or not isinstance(sku, str) or not sku.isalnum() or not event_ref
            or any(type(value) is not int for value in (regular_price, price, landed_cost, valid_until))
            or not now < valid_until <= min(now + 3600, market.closes_at)
            or not 0 < landed_cost or not _campaign_price_allowed(
                price, regular_price, comparison, assortment=isinstance(event_ref, str) and event_ref.startswith("assortment:"))
            or market.net_sale(price) <= landed_cost):
        return False
    term = {"event_ref": event_ref, "price": price, "valid_until": valid_until, "unit_ids": list(unit_ids)}
    if comparison is not None:
        if not unit_ids or not isinstance(unit_costs, dict) or any(
                type(unit_costs.get(unit)) is not int or not 0 < unit_costs[unit] < market.net_sale(price)
                for unit in unit_ids):
            return False
        term.update(comparison=comparison, unit_costs={unit: unit_costs[unit] for unit in unit_ids})
    return store.observe(market.epoch, f"campaign_price:{sku}", event_ref, now, now, term)


def campaign_terms(store, epoch, skus, now):
    terms = {}
    if skus is None:
        with store.connection() as db:
            sources = db.execute(
                """SELECT DISTINCT source FROM observation WHERE epoch=? AND source LIKE 'campaign_price:%'
                   AND observed_at BETWEEN ? AND ? AND recorded_at<=?""", (epoch, now - 3600, now, now),
            ).fetchall()
        skus = (source.split(":", 1)[1] for source, in sources)
    for sku in set(skus):
        latest = store.memory(epoch, f"campaign_price:{sku}", now, 3600, limit=1)
        if latest and now < latest[0]["body"]["valid_until"]:
            terms[sku] = latest[0]["body"]
    return terms


def eligible_campaign_units(store, market, *, sku, price, inventory, observed_at, now, valid_until,
                            exclude_reserved=True, comparison=None, unit_costs=None):
    """Match each advertised unit to fresh stock, expiry, list price and actual cost."""
    if (not market.current(now) or not isinstance(inventory, dict) or inventory.get("round") != 4
            or not isinstance(inventory.get("units"), list) or type(observed_at) is not int
            or not 0 <= now - observed_at <= 30
            or comparison is not None and (not isinstance(comparison, dict) or not isinstance(unit_costs, dict))
            or not now < valid_until <= market.closes_at or type(price) is not int or price <= 0):
        return ()
    stock = {}
    for row in inventory["units"]:
        if not isinstance(row, dict) or row.get("sku") != sku or row.get("grade") not in {"A", "B", "C"}:
            continue
        unit, expiry, cost, regular = (row.get(field) for field in ("unit", "expires_at", "cost", "list_price"))
        if (not isinstance(unit, str) or not unit or expiry is not None and
                (type(expiry) not in (float, int) or expiry <= valid_until)
                or type(cost) is not int or not 0 < cost < market.net_sale(price)
                or not _campaign_price_allowed(price, regular, comparison)):
            continue
        if comparison is not None and (row.get("grade") != comparison["grade"] or type(unit_costs.get(unit)) is not int
                                       or not cost <= unit_costs[unit] < market.net_sale(price)):
            continue
        stock[unit] = row
    reserved = set(store.reserved_units(tuple(stock))) if stock and exclude_reserved else set()
    return tuple(sorted((row for unit, row in stock.items() if unit not in reserved),
                        key=lambda row: (row.get("expires_at") is None, row.get("expires_at") or 0, row["unit"])))


def register_campaign_batch(store, market, *, sku, price, inventory, observed_at, now, valid_until, event_ref,
                            comparison=None, unit_costs=None):
    if not isinstance(event_ref, str) or not event_ref or not now < valid_until <= now + 3600:
        return {"action": "invalid_campaign"}
    stock = eligible_campaign_units(store, market, sku=sku, price=price, inventory=inventory,
                                    observed_at=observed_at, now=now, valid_until=valid_until,
                                    comparison=comparison, unit_costs=unit_costs)
    previous = store.observation(market.epoch, f"campaign_price:{sku}", event_ref, now)
    if previous is not None:
        if (previous["price"], previous["valid_until"], previous.get("comparison")) != (price, valid_until, comparison):
            return {"action": "invalid_campaign"}
        remaining = {row["unit"] for row in stock}.intersection(previous.get("unit_ids", ()))
        return {"action": "already_registered", "available": len(remaining), "price": price, "valid_until": valid_until}
    if len(stock) < 2:
        return {"action": "needs_more_stock", "available": len(stock)}
    units = [row["unit"] for row in stock]
    landed = max(row["cost"] if comparison is None else unit_costs[row["unit"]] for row in stock)
    saved = record_campaign_price(store, market, now=now, event_ref=event_ref, sku=sku, regular_price=stock[0]["list_price"],
                                  price=price, landed_cost=landed, valid_until=valid_until, unit_ids=units,
                                  comparison=comparison, unit_costs=unit_costs)
    return {"action": "ready" if saved else "invalid_campaign", "available": len(stock),
            "price": price, "valid_until": valid_until}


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
    is_discount = any(actual.price < former.price for former, actual in stock)
    header = f"[마감임박] seochanit Shop · {TITLES[kind]}" if is_discount else f"[seochanit Shop] {TITLES[kind]}"
    lines = []
    for former, actual in stock:
        grade = f" · {actual.grade}등급" if actual.grade in {"A", "B", "C"} else ""
        old = f" (기준가 {former.price:,})" if actual.price < former.price else ""
        name = actual.name
        count = f"{actual.quantity}묶음 · "
        if is_discount:
            name = PACK_COUNT.sub("", name)
            count = ""
        label = " ".join(name.split())[:100] or actual.sku
        lines.append(f"- {label} ({actual.sku}) · {count}묶음당 {actual.price:,} credits{old}{grade}")
    end = datetime.fromtimestamp(valid_until, KST).strftime("%m-%d %H:%M KST")
    terms = (f"할인 종료 {end}. 재고와 유통기한은 문의해 주세요." if is_discount
             else f"{end}까지 또는 재고 소진 시까지. 현재 수량과 유통기한은 문의해 주세요.")
    if refund_ready is True:
        terms += " 이번 행사로 정산한 상품은 정산 후 72시간 이내 사유와 관계없이 상품값 전액을 환불합니다. 주문 번호를 이 대화에 알려주세요."
    else:
        terms += " " + SHOP_SUPPORT
    return {"text": "\n".join((header, *lines, terms, card_url)), "fingerprint": fingerprint,
            "expires_at": min(valid_until, *(min(row.valid_until, row.observed_at + 30) for row, _ in stock))}
