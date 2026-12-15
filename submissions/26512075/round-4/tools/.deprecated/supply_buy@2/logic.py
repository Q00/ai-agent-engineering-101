import fcntl
import hashlib
import json
import os
import re
import time

import httpx

STATE = "supply_state.json"
LOCK = "supply_buy.lock"
MAX_TOTAL = 50000


def save(state):
    with open("supply_state.tmp", "w") as f:
        json.dump(state, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace("supply_state.tmp", STATE)


def load():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return None


def positive_integer(value):
    return type(value) is int and value > 0


def valid_quote(q, chain, sku, qty, requested_at):
    if not isinstance(q, dict) or not isinstance(chain, dict):
        return False
    if q.get("sku", sku) != sku or type(q.get("qty", qty)) is not int or q.get("qty", qty) != qty:
        return False
    units = q.get("units")
    if not isinstance(units, list) or len(units) != qty:
        return False
    ids = set()
    goods = 0
    now = time.time()
    for unit in units:
        if not isinstance(unit, dict) or unit.get("sku") != sku:
            return False
        uid = unit.get("unit")
        if not isinstance(uid, str) or not uid.strip() or uid in ids or not positive_integer(unit.get("cost")):
            return False
        expiry = unit.get("expires_at")
        if expiry is None:
            if unit.get("kind") != "goods":
                return False
        elif type(expiry) not in (int, float) or not expiry > now:
            return False
        ids.add(uid)
        goods += unit["cost"]

    total, storage, fees = q.get("total"), q.get("storage"), q.get("forum_fees")
    if not positive_integer(total) or total > MAX_TOTAL or type(q.get("goods")) is not int or q["goods"] != goods:
        return False
    if any(type(n) is not int or n < 0 for n in (storage, fees)) or total != goods + storage + fees:
        return False
    quote_id, ttl = q.get("quote"), q.get("expires_in")
    if not isinstance(quote_id, str) or not quote_id.strip() or not positive_integer(ttl):
        return False
    if time.monotonic() - requested_at >= ttl:
        return False
    pay, address = q.get("pay"), chain.get("market_address")
    if not isinstance(pay, dict) or not isinstance(address, str) or not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
        return False
    scale = str(chain.get("credit_wei"))
    if not re.fullmatch(r"[1-9][0-9]*", scale) or str(pay.get("wei")) != str(total * int(scale)):
        return False
    return (isinstance(pay.get("to"), str) and pay["to"].lower() == address.lower()
            and pay.get("data") == "0x" + hashlib.sha256(quote_id.encode()).hexdigest())


def settle(client, kit, headers, state):
    try:
        response = client.post(kit.market + "/api/supply", headers=headers,
                               json={"quote": state["quote"], "tx_hash": state["tx_hash"]})
        try:
            body = response.json()
        except ValueError:
            body = response.text
        if response.status_code == 200:
            state.update(status="completed", result=body)
            save(state)
        return {"status": response.status_code, "body": body, "state": state}
    except (httpx.HTTPError, OSError) as exc:
        return {"error": "settlement uncertain; recover without another transfer", "detail": str(exc), "state": state}


def transact(args, kit):
    state = load()
    recovering = args["mode"] == "recover"
    if recovering and not state:
        return {"error": "no saved transaction"}
    if not recovering and state and state.get("status") not in ("completed", "rejected_before_payment"):
        return {"error": "previous payment pending; do not repay", "state": state}

    headers = {"Authorization": "Bearer " + kit.token("shop")}
    with httpx.Client(timeout=25) as client:
        if recovering:
            response = client.get(kit.market + "/api/inventory", headers=headers)
            response.raise_for_status()
            inventory = response.json()
            ids = {u["unit"] for u in inventory.get("units", [])}
            if state.get("units") and set(state["units"]) <= ids:
                state["status"] = "completed"
                save(state)
                return {"state": state, "inventory": inventory}
            if state.get("status") == "completed":
                return {"state": state, "inventory": inventory}
            if not state.get("tx_hash"):
                return {"error": "payment outcome unknown; investigate before repayment", "state": state,
                        "inventory": inventory}
        else:
            sku, qty = args["sku"], args["qty"]
            chain = client.get(kit.market + "/api/chain")
            chain.raise_for_status()
            requested_at = time.monotonic()
            response = client.post(kit.market + "/api/supply", headers=headers, json={"sku": sku, "qty": qty})
            if response.status_code != 402:
                return {"error": "quote unavailable", "status": response.status_code, "body": response.text}
            quote = response.json()
            if not valid_quote(quote, chain.json(), sku, qty, requested_at):
                return {"error": "unsafe quote", "quote": quote}
            if state and state.get("status") == "completed" and state.get("quote") == quote["quote"]:
                return {"status": 200, "body": state.get("result"), "state": state}
            pay = quote["pay"]
            state = {"status": "payment_initiated", "sku": sku, "qty": qty, "quote": quote["quote"],
                     "total": quote["total"], "units": [u["unit"] for u in quote["units"]],
                     "pay": pay, "quoted_units": quote["units"], "created": time.time()}
            save(state)
            try:
                state["tx_hash"] = kit.pay(pay["to"], int(pay["wei"]), pay["data"], role="shop")
            except Exception as exc:
                return {"error": "payment uncertain; do not repay", "detail": str(exc), "state": state}
            state["status"] = "payment_submitted"
            save(state)
        return settle(client, kit, headers, state)


def run(args, kit):
    mode = args.get("mode")
    if mode not in ("buy", "recover"):
        raise ValueError("mode must be buy or recover")
    if mode == "buy":
        sku = args.get("sku")
        if not isinstance(sku, str) or not sku or sku != sku.strip() or not positive_integer(args.get("qty")) or args["qty"] > 3:
            raise ValueError("buy requires an exact sku and integer qty from 1 to 3")
    # The state file is replaced atomically, so lock a separate stable inode.
    with open(LOCK, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"error": "another supply transaction is in progress"}
        return transact(args, kit)
