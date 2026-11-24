"""Public shop descriptions, truthful forum drafts and weak demand hints."""

from dataclasses import dataclass
import hashlib

from .policy import match_catalog, normalize
from .store import json_text

WANTED = ("구해요", "구합니다", "찾아요", "찾습니다", "필요해요", "있나요", "살수있나요")
WITHDRAWN = ("구했어요", "구했습니다", "필요없", "판매합니다", "팔아요")
SHOP_INTRO = "안녕하세요, seochanit입니다. 지금 판매 가능한 재고를 확인해 빠르게 안내합니다."
SHOP_CONTACT = "상품명이나 SKU, 필요한 수량·시각을 알려주시면 가격·등급·유통기한을 확인해 드립니다."
SHOP_SUPPORT = "결제 후 문제가 생기면 같은 대화에서 원래 거래를 확인해 드립니다."


@dataclass(frozen=True)
class ForumHint:
    post_id: int
    sku: str
    observed_at: int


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
        closed = any(word in query for word in WITHDRAWN)
        if not closed and not any(word in query for word in WANTED):
            continue
        matches = match_catalog(query, catalog)
        if len(matches) != 1:
            continue
        key = (author, matches[0])
        hint = ForumHint(ident, matches[0], int(ts))
        current = recent.get(key)
        if current is None or (hint.observed_at, hint.post_id) > (current[0].observed_at, current[0].post_id):
            recent[key] = (hint, closed)
    wanted = (hint for hint, closed in recent.values() if not closed)
    return tuple(sorted(wanted, key=lambda row: (-row.observed_at, -row.post_id))[:min(limit, 10)])


@dataclass(frozen=True)
class PublicItem:
    sku: str
    name: str
    quantity: int
    observed_at: int
    valid_until: int
    inventory_ref: str


def current_items(items, now):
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
    return tuple(sorted(found.values(), key=lambda row: (-row.quantity, row.sku))[:3])


def _labels(items):
    return [f'{" ".join(row.name.split())[:100]} ({row.sku})' for row in items]


def card_description(items, now):
    available = _labels(current_items(items, now))
    details = " 판매 확인 품목 " + ", ".join(available) + "." if available else ""
    return " ".join((SHOP_INTRO, SHOP_CONTACT, SHOP_SUPPORT)) + details


def forum_draft(items, now, *, a2a_ready, previous_fingerprint=None, last_published_at=None):
    """Prepare a draft for the operator, without sending a market request."""
    stock = current_items(items, now)
    if not a2a_ready or not stock or (last_published_at is not None and now - last_published_at < 300):
        return None
    # Fingerprint substantive change only. Routine refreshes must not generate duplicate posts.
    lines = _labels(stock)
    fingerprint = hashlib.sha256(json_text(sorted(lines)).encode("utf-8")).hexdigest()
    if fingerprint == previous_fingerprint:
        return None
    return {
        "text": SHOP_INTRO + "\n- " + "\n- ".join(lines) + "\n" + SHOP_CONTACT + " " + SHOP_SUPPORT,
        "fingerprint": fingerprint,
        "expires_at": min(min(row.valid_until, row.observed_at + 30) for row in stock),
        "inventory_refs": list(dict.fromkeys(row.inventory_ref for row in stock)),
    }
