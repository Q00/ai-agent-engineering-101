"""Run the course mini-app chat route with a deterministic, isolated payment adapter."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from threading import Event, Lock
from types import SimpleNamespace
from uuid import uuid4

from payment import Journal, Payment
from protocol import CONTRACT_SCHEMA, seal, validate_mandate

ROOT = Path(__file__).resolve().parent
KIT = Path(__file__).resolve().parents[3] / "scripts" / "round4"
SELLER = "round4-shop-demo"
SKU = "G3314c8d9"
PRICE = 5700


class Shop:
    """One offline trade through the course mini-app chat API."""

    def __init__(self, payment):
        self.payment = payment
        self.quote = None
        self.app_tools = {}
        self.lock = Lock()

    def deliver(self, message):
        with self.lock:
            try:
                message.answer = self.reply(message.user, message.text)
            except ValueError as error:
                message.answer = {"reply": str(error), "ok": False}
        message.done.set()
        return message

    def reply(self, user, text):
        words = text.split()
        if len(words) == 3 and words[0] == "quote":
            if self.payment.state != "awaiting_agreement":
                raise ValueError("this demo accepts one trade per journal")
            sku, budget_text = words[1:]
            if sku != SKU or not budget_text.isascii() or not budget_text.isdecimal():
                raise ValueError(f"use quote {SKU} <budget>")
            budget = int(budget_text)
            if budget < PRICE:
                raise ValueError("budget below the seller's offer")
            offer = {"offer_id": "offer-" + uuid4().hex, "sku": SKU, "grade": "B",
                     "quantity": 1, "total": PRICE, "currency": "credits"}
            self.quote = {"buyer": user, "seller": SELLER, "request": text, "offer": offer}
            return {"ok": True, "reply": f"Offer {offer['offer_id']} for {PRICE} credits. "
                                         f"Send accept {offer['offer_id']} to agree.", "offer": offer}

        if self.quote is None or user != self.quote["buyer"]:
            raise ValueError("a quote for this buyer is required")
        offer = self.quote["offer"]
        if words == ["accept", offer["offer_id"]]:
            agreement = {**self.quote, "acceptance": text,
                         "summary": f"{user} agreed to buy {offer['sku']} grade {offer['grade']} "
                                    f"from {SELLER} for {offer['total']} credits."}
            body = {"schema": CONTRACT_SCHEMA, "contract_id": "w13-" + uuid4().hex,
                    "parties": {"user": user, "seller": SELLER}, "offer": dict(offer)}
            route = self.payment.begin(agreement, seal(body))
            reply = "Payment requires confirmation. Send y or n." if route == "confirm" else self.payment.state
            return {"ok": True, "reply": reply, "route": route, "state": self.payment.state}
        if words in (["y"], ["n"]):
            self.payment.confirm(words == ["y"], user)
        elif words == ["refund", offer["offer_id"]]:
            self.payment.refund()
        else:
            raise ValueError("command or offer ID did not match")
        return {"ok": True, "reply": self.payment.state, "state": self.payment.state}


def chat_event(_kind, source, text):
    user = source.removeprefix("a person in your app (").removesuffix(")")
    return SimpleNamespace(user=user, text=text, done=Event(), answer=None)


def create_app(path, mandate):
    sys.path.insert(0, str(KIT))
    from miniapp import app

    validate_mandate(mandate)
    shop = Shop(Payment(Journal(path), mandate))
    return app(ROOT, shop, SimpleNamespace(tools={}), chat_event, name="Round 4 Shop — Week 13")


async def demonstration(web, confirm=False):
    import httpx

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web), base_url="http://miniapp") as client:
        (await client.get("/")).raise_for_status()
        (await client.get("/miniapp.js")).raise_for_status()

        async def chat(text):
            response = (await client.post("/api/chat", json={"text": text, "user": "buyer-demo"}))
            response.raise_for_status()
            result = response.json()
            if not result.get("ok"):
                raise RuntimeError(result.get("reply") or "chat failed")
            return result

        quote = await chat(f"quote {SKU} 6000")
        offer_id = quote["offer"]["offer_id"]
        trade = await chat(f"accept {offer_id}")
        expected = "awaiting_confirmation" if confirm else "settled"
        if trade["state"] != expected:
            raise RuntimeError(f"unexpected settlement state: {trade['state']}")
        if confirm:
            answer = input(trade["reply"] + " ").strip().lower()
            if answer not in {"y", "n"}:
                raise ValueError("answer must be y or n")
            trade = await chat(answer)
            if answer == "n":
                if trade["state"] != "rejected":
                    raise RuntimeError("decline did not reject payment")
                return trade["state"]
        refunded = await chat(f"refund {offer_id}")
        if refunded["state"] != "refunded":
            raise RuntimeError("refund did not complete")
        return refunded["state"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new JSONL path (existing logs stay intact)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--serve", action="store_true", help="serve the mini-app on localhost:8783")
    mode.add_argument("--confirm", action="store_true", help="lower the limit and ask for y/n")
    args = parser.parse_args()
    mandate = json.loads((ROOT / "mandate.json").read_text(encoding="utf-8"))
    if args.confirm:
        mandate["auto_limit"] = PRICE - 1
    try:
        web = create_app(args.output, mandate)
        if args.serve:
            import uvicorn
            uvicorn.run(web, host="127.0.0.1", port=8783)
        else:
            state = asyncio.run(demonstration(web, args.confirm))
            print(f"Mini-app trade state: {state}")
            print(f"Journal: {args.output}")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Run failed: {error}\n")


if __name__ == "__main__":
    main()
