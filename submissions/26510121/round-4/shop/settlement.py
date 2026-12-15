"""Match signed stock checkouts to the official public settlement ledger."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
import json
from math import isfinite


def stored_stock_claims(operation, unit, token, shop):
    """Check the stored checkout's claims against its local stock reservation."""
    try:
        _, body, _ = token.split(".")
        checkout = json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (AttributeError, TypeError, ValueError):
        return None
    if (not isinstance(checkout, dict) or checkout.get("shop") != shop
            or checkout.get("task") != operation or checkout.get("unit") != unit
            or checkout.get("currency") != "credits" or type(checkout.get("iat")) is not int
            or type(checkout.get("price")) is not int or checkout["price"] <= 0
            or not isinstance(checkout.get("item"), str) or not checkout["item"]
            or not isinstance(checkout.get("shop_url"), str) or not checkout["shop_url"].startswith("https://")):
        return None
    return checkout


def pending_sales(store, shop):
    sales = {}
    for operation, unit, token in store.pending_stock_checkouts():
        checkout = stored_stock_claims(operation, unit, token, shop)
        if checkout is None:
            continue
        digest = urlsafe_b64encode(sha256(token.encode()).digest()).rstrip(b"=").decode()
        sales[digest] = (operation, checkout)
    return sales


def reconcile_stock_sales(store, sales, events):
    """Advance once after the market reports the exact checkout, SKU, unit and amount."""
    completed = 0
    for event in events:
        if event.get("round") != 4 or event.get("kind") != "settle":
            continue
        data, seq, stamp = event.get("data"), event.get("seq"), event.get("ts")
        if (not isinstance(data, dict) or data.get("sealed") or not isinstance(data.get("checkout_hash"), str)
                or type(seq) is not int or seq <= 0 or type(stamp) not in (int, float) or not isfinite(stamp)):
            continue
        expected = sales.get(data["checkout_hash"])
        if expected is None:
            continue
        operation, checkout = expected
        url, amount, fee = data.get("shop"), data.get("amount"), data.get("shop_fee")
        if (not isinstance(url, str) or url.rstrip("/") != checkout["shop_url"].rstrip("/")
                or data.get("sku", data.get("item")) != checkout["item"] or data.get("unit") != checkout["unit"]
                or type(amount) is not int or amount != checkout["price"] or type(fee) is not int
                or not 0 <= fee <= amount or stamp < checkout["iat"]):
            continue
        completed += store.complete(operation, f"market-ledger:{seq}", amount - fee, int(stamp))
    return completed
