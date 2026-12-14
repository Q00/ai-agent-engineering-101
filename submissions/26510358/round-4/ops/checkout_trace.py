"""Compare the receipts a shop emitted with the hashes the market actually settled.

The market customer's Visit.buy(agent) selects a top-level checkout_jwt or signed ACP receipt.
The buyer can also pass an explicit JWT from checkouts[]. On 12/02, ledger settlements #58316
and #60995 matched exact hashes from array-only replies. The ledger does not record which
client action selected them, so a reply requiring selection does not establish payment failure.
"""
import base64
import hashlib
import re
from collections import Counter

SIGNATURE_REPORT = re.compile(r"서명.{0,45}(?:거절|실패|불일치|아니|맞지|안 맞|일치하지|확인되지|확인 안)")
FIELDS = {"unit": "unit", "item": "sku", "price": "price", "claim": "grade", "warranty_hours": "warranty_hours"}


def trace(messages, ledger, shop_url, verify=None):
    counters = Counter()
    pairs = set()
    settled = {(data.get("buyer"), data.get("unit"), data.get("checkout_hash"))
               for event in ledger if event["kind"] == "settle"
               for data in (event.get("data") or {},) if data.get("shop") == shop_url}
    quotes = set()
    for row in messages:
        reply = row.get("reply")
        data = (reply.get("data") if isinstance(reply, dict) else row.get("response_data")) or {}
        if not isinstance(data, dict):
            data = {}
        jwt = data.get("checkout_jwt")
        emitted = data.get("checkouts") or ([data] if jwt else [])
        receipt = data if data.get("sig_seller") else data.get("receipt")
        signed_receipt = isinstance(receipt, dict) and bool(receipt.get("sig_seller"))
        auto_selectable = (isinstance(jwt, str) and bool(jwt)) or signed_receipt
        offered = bool(emitted) or signed_receipt
        buyer = row.get("claimed_from") or row.get("from")
        counters["quoted_turns"] += offered
        counters["auto_selectable_turns"] += auto_selectable
        counters["selection_needed_turns"] += offered and not auto_selectable
        counters["without_checkout"] += not offered
        counters["signature_reports"] += bool(SIGNATURE_REPORT.search(str(row.get("text") or "")))
        for co in emitted:
            counters["issued"] += 1
            if not isinstance(co, dict):
                counters["invalid"] += 1
                continue
            token, unit = co.get("checkout_jwt"), co.get("unit")
            if buyer and unit:
                pairs.add((buyer, unit))
            if not isinstance(token, str) or not token:
                counters["invalid"] += 1
                continue
            digest = base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()).decode().rstrip("=")
            if buyer and unit:
                quotes.add((buyer, unit, digest))
            if verify is None:
                counters["unchecked"] += 1
                continue
            body = verify(token)
            if not isinstance(body, dict):
                counters["invalid"] += 1
            elif any(field not in co for field in FIELDS.values()):
                counters["unchecked"] += 1
            elif body.get("shop_url") != shop_url or any(body.get(key) != co[field] for key, field in FIELDS.items()):
                counters["field_mismatch"] += 1
            else:
                counters["verified"] += 1
    return {**{key: counters[key] for key in ("issued", "quoted_turns", "auto_selectable_turns", "selection_needed_turns",
                                              "without_checkout", "signature_reports",
                                              "verified", "invalid", "unchecked", "field_mismatch")},
            "buyer_units": len(pairs), "unique_receipts": len(quotes),
            "matched_receipts": sum(key in settled for key in quotes)}


def summary(t):
    return (f"최근 60분 결제서 제안 {t['quoted_turns']}건 · JWT 발행 {t['issued']}장 · "
            f"가게명으로 자동 선택 {t['auto_selectable_turns']}건 · 개별 선택 필요 {t['selection_needed_turns']}건 · "
            f"같은 손님·상품 유닛·결제서 해시로 확인한 정산 {t['matched_receipts']}건 · "
            f"서명 문제 제보 {t['signature_reports']}건")


def signed_verifier(shop):
    if not shop.get("pubkey"):
        return None
    import sys
    from pathlib import Path
    kit = str(Path(__file__).resolve().parents[4] / "scripts/round4")
    if kit not in sys.path:
        sys.path.insert(0, kit)
    try:
        from market_kit import jwt_payload
    except ImportError:
        return None
    return lambda token: jwt_payload(token, shop["pubkey"])
