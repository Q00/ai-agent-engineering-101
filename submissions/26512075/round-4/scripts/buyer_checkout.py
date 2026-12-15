"""Signed quote and confirmation client for an external Round 4 buyer agent."""
import argparse
import base64
import json
from pathlib import Path
import sys
import time
from uuid import uuid4
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2] / "scripts" / "round4")]
import market_kit as market
from negotiation import ADDRESS, MAX_PRICE, canonical, identifier, integer


def make_message(sign, buyer, seller, market_id, chain, item, *, quote=None, max_price=None, message_id=None):
    if not identifier(item) or not ADDRESS.fullmatch(seller) or not ADDRESS.fullmatch(buyer):
        raise ValueError("Invalid SKU or wallet address")
    now = int(time.time() * 1000)
    if quote is None:
        task, context = uuid4().hex, uuid4().hex
        action = dict(protocol="r4-offer/1", intent="quote", item=item)
    else:
        if any(quote.get(k) != v for k, v in dict(buyer=buyer, seller=seller, market=market_id, chain=chain).items()):
            raise ValueError("Quote identity or market changed")
        offer = quote["offer"]
        task, context = offer["taskId"], quote["contextId"]
        if (set(offer) != {"taskId","item","unit","price","version","expiresAt"} or offer["item"] != item
                or not all(identifier(v) for v in (task, context, offer["unit"], offer["version"]))
                or not integer(offer["expiresAt"], now + 1, 2**53-1)
                or not integer(max_price, 1, MAX_PRICE) or not integer(offer["price"], 1, max_price)):
            raise ValueError("Quote is expired or outside the approved purchase terms")
        action = dict(protocol="r4-checkout/1", intent="confirm", route="jwt", offer=offer, nonce=uuid4().hex)
    # A retry for this version uses the same logical confirmation but a fresh wallet proof.
    mid = message_id or (quote["offer"]["version"] if quote else uuid4().hex)
    action.update(buyer=buyer, seller=seller, market=market_id, chain=chain, taskId=task, contextId=context,
                  messageId=mid, proofExpiresAt=now + 90_000)
    return dict(role="ROLE_USER", messageId=mid, taskId=task, contextId=context,
                parts=[{"data": dict(protocol=action["protocol"], action=action, signature=sign(action))}])


def run(args):
    seller = args.seller.lower()
    if not args.wallet.is_file():
        raise ValueError("Existing registered buyer wallet file required")
    wallet = market.maroo.Wallet.from_hex(args.wallet.read_text())
    buyer = wallet.address.lower()
    if buyer == seller:
        raise ValueError("External buyer wallet required")
    quote = json.load(sys.stdin) if args.command == "confirm" else None
    if args.command == "confirm" and not isinstance(quote, dict):
        raise ValueError("Confirmation requires the saved quote")
    message = make_message(lambda obj: base64.b64encode(wallet.sign(canonical(obj))).decode(), buyer, seller,
                           args.market_id, args.chain, args.item, quote=quote, max_price=args.max_price)
    if urlsplit(args.market_url).scheme != "https":
        raise ValueError("HTTPS market required")
    with httpx.Client(timeout=60) as client:
        listing = client.get(args.market_url.rstrip("/") + "/api/shops")
        listing.raise_for_status()
        matches = [s for s in listing.json()["shops"] if s["pubkey"].lower() == seller]
        if len(matches) != 1 or urlsplit(matches[0]["url"]).scheme != "https":
            raise ValueError("Registered seller HTTPS endpoint unavailable")
        url = matches[0]["url"].rstrip("/")
        res = client.post(url + "/", headers={"A2A-Version":"1.0"}, json={
            "jsonrpc":"2.0", "id":message["messageId"], "method":"SendMessage", "params":{"message":message}})
        res.raise_for_status()
        rpc = res.json()
    if rpc.get("id") != message["messageId"] or "error" in rpc:
        raise ValueError("Seller declined the request or returned an unrelated response")
    task = rpc["result"]["task"]
    if (task["id"], task["contextId"]) != (message["taskId"], message["contextId"]):
        raise ValueError("Unrelated seller task")
    parts = [p["data"] for a in task.get("artifacts", []) for p in a["parts"] if "data" in p]
    if len(parts) != 1:
        raise ValueError("Seller did not return a single offer or checkout")
    if quote is None:
        offer = parts[0]["offer"]
        if parts[0].get("kind") != "offer" or offer["taskId"] != task["id"] or offer["item"] != args.item:
            raise ValueError("Seller returned an unrelated offer")
        return dict(buyer=buyer, seller=seller, market=args.market_id, chain=args.chain, contextId=task["contextId"], offer=offer)
    token = parts[0]["checkout_jwt"]
    header = market.b64url(canonical({"alg": "EIP191", "typ": "JWT"}))
    if not isinstance(token, str) or token.partition(".")[0] != header:
        raise ValueError("Unexpected checkout signature format")
    claims = market.jwt_payload(token, market.maroo.normalize_address(seller))
    offer = quote["offer"]
    expected = dict(shop_url=url, item=args.item, price=offer["price"], task=offer["taskId"], unit=offer["unit"],
                    version=offer["version"], buyer=buyer, currency="credits")
    if (not isinstance(claims, dict) or any(claims.get(k) != v for k,v in expected.items())
            or not integer(claims.get("exp"), int(time.time()) + 1, offer["expiresAt"] // 1000)):
        raise ValueError("Checkout signature or purchase terms do not match")
    return {"checkout_jwt": token}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["quote", "confirm"])
    parser.add_argument("--seller", required=True, help="registered seller wallet address")
    parser.add_argument("--wallet", type=Path, required=True, help="external buyer's existing local buyer_wallet.key")
    parser.add_argument("--item", required=True)
    parser.add_argument("--market-url", default="https://market.ourolabs.ai")
    parser.add_argument("--market-id", required=True)
    parser.add_argument("--chain", type=int, required=True)
    parser.add_argument("--max-price", type=int, help="required for confirm, in credits")
    try:
        print(json.dumps(run(parser.parse_args()), ensure_ascii=False))
    except (OSError, ValueError, httpx.HTTPError, KeyError, TypeError) as error:
        sys.exit(f"Buyer checkout failed ({type(error).__name__}): check registration, terms and seller availability")
