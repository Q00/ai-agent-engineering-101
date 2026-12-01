"""The user's agent: a scripted buyer that negotiates with our seller agent over A2A and writes down every turn.

The seller is the Round 4 shop agent of this submission (yms979 on market.ourolabs.ai): it answers a customer's message
with an offer and a checkout it signed with its shop wallet. The buyer here has no model: it asks, makes one counter-offer
when the first price is over its target, and accepts when the seller's last price fits its budget. No money moves in
this file; a checkout that is not paid simply lapses.

    python user_agent.py                      one live negotiation, saved under logs/negotiation-<time>.json
    python user_agent.py --shop-url http://127.0.0.1:8810     the same against a local endpoint

What is kept of a checkout: its claims and the SHA-256 of the signed string. The signature itself is left out, so the
log cannot be used to pay for that unit.
"""
import argparse
import base64
import hashlib
import json
import time
import urllib.request
import uuid
from pathlib import Path

MARKET = "https://market.ourolabs.ai"
SELLER = "yms979"
USER = "운영점검-week13"          # the shop's own statistics leave out senders that start with 운영점검
GOAL = {"want": "둥굴레차", "target": 2700, "budget": 3000}
KEEP = ("id", "item", "unit", "price", "claim", "currency", "iat", "shop", "shop_url", "warranty_hours", "private")


def shop_url(name=SELLER):
    """The seller's A2A endpoint from the market's public shop list."""
    with urllib.request.urlopen(MARKET + "/api/shops", timeout=20) as r:
        data = json.load(r)
    for s in (data.get("shops") if isinstance(data, dict) else data) or []:
        if s.get("name") == name and s.get("url"):
            return s["url"]
    raise RuntimeError(f"{name} is not on the market's shop list")


def send(url, text, sender, timeout=60):
    """One A2A SendMessage. Returns (what the seller said, the data part of its answer)."""
    msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}], "metadata": {"from": sender}}
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": msg}}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/", data=body,
                                 headers={"content-type": "application/json", "A2A-Version": "1.0", "user-agent": "week13-user-agent"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.load(r)
    if "error" in out:
        raise RuntimeError(f"seller answered with an error: {out['error']}")
    task = out.get("result", {}).get("task") or out.get("result", {})
    said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
    data = [p["data"] for a in task.get("artifacts") or [] for p in a.get("parts", []) if "data" in p]
    return said, (data[0] if data and isinstance(data[0], dict) else {})


def checkout_claims(jwt):
    """The claims of a checkout JWT and the hash of the whole signed string (the signature is not kept)."""
    part = jwt.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    kept = {k: claims.get(k) for k in KEEP}
    kept["unit_expires_at"] = ((claims.get("cert") or {}).get("cert") or {}).get("expires_at")
    kept["jwt_sha256"] = hashlib.sha256(jwt.encode()).hexdigest()
    return kept


def negotiate(url, goal=GOAL, user=USER, say=print):
    """Ask, counter once, accept or walk away. Returns {"goal", "endpoint", "turns", "agreement"}."""
    turns = []

    def user_says(text):
        turns.append({"n": len(turns) + 1, "role": "user", "text": text, "ts": round(time.time(), 3)})
        say(f"  user   > {text}")
        said, data = send(url, text, user)
        row = {"n": len(turns) + 1, "role": "seller", "text": said, "ts": round(time.time(), 3)}
        if data.get("checkout_jwt"):
            row["offer"] = {k: data.get(k) for k in ("sku", "name", "grade", "price", "list_price")}
            row["checkout"] = checkout_claims(data["checkout_jwt"])
        turns.append(row)
        say(f"  seller > {said}")
        return row

    first = user_says(f"{goal['want']} 있어요?")
    last, counter = first, None
    if first.get("checkout") and first["checkout"]["price"] > goal["target"]:
        counter = goal["target"]
        last = user_says(f"{goal['want']} {counter:,}원에 주시면 살게요. 조금만 깎아 주실 수 있나요?")
    agreement = {"agreed": False, "user": "user-agent:" + user, "seller": SELLER, "turns": len(turns)}
    if not last.get("checkout"):
        agreement["why"] = "the seller made no offer with a checkout"
    elif goal["want"] not in str(last["offer"].get("name")):
        # 12-01: asked for bean sprouts, got spinach "of the same kind"; a price check alone would take a cheap substitute
        agreement["why"] = f"the seller offered something else ({last['offer'].get('name')}) instead of {goal['want']}"
        say(f"  user   : walks away ({agreement['why']})")
    elif last["checkout"]["price"] > goal["budget"]:
        agreement["why"] = f"the seller's last price {last['checkout']['price']} is over the budget {goal['budget']}"
        say(f"  user   : walks away ({agreement['why']})")
    else:
        final = user_says("그럼 1번으로 할게요. 결제서 주세요.")
        co = final.get("checkout")
        if not co or co["price"] > goal["budget"] or goal["want"] not in str(final["offer"].get("name")):
            agreement.update(turns=len(turns), why="no checkout for the wanted item at an acceptable price came back on acceptance")
        else:
            agreement = {
                "agreed": True, "user": "user-agent:" + user, "seller": co["shop"], "sku": co["item"],
                "name": final["offer"]["name"], "grade": co["claim"], "price": int(co["price"]),
                "first_offer": int(first["checkout"]["price"]), "counter_offer": counter, "turns": len(turns),
                "agreed_at": int(final["ts"]), "checkout": co,
                "statement": (f"user-agent:{user} and {co['shop']} agree on 1 x {final['offer']['name']} (grade {co['claim']}) "
                              f"for {int(co['price']):,} credits, as on the seller's checkout {co['id']}."),
            }
            say(f"  agreed : {agreement['statement']}")
    return {"goal": goal, "endpoint": url, "turns": turns, "agreement": agreement}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--shop-url", help="the seller's A2A endpoint (default: looked up on the market's shop list)")
    ap.add_argument("--want", default=GOAL["want"], help="what the user wants, in the customer's words")
    ap.add_argument("--target", type=int, default=GOAL["target"], help="the price the user's agent asks for when the first offer is higher")
    ap.add_argument("--budget", type=int, default=GOAL["budget"], help="the most the user's agent will accept")
    a = ap.parse_args()
    url = a.shop_url or shop_url()
    print(f"[negotiation] {time.strftime('%Y-%m-%d %H:%M:%S %Z')} seller endpoint {url}")
    out = negotiate(url, {"want": a.want, "target": a.target, "budget": a.budget})
    path = Path(__file__).resolve().parent / "logs" / f"negotiation-{time.strftime('%m%d-%H%M%S')}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[negotiation] {'agreed' if out['agreement']['agreed'] else 'no deal'}; saved {path.name}")
    return 0 if out["agreement"]["agreed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
