import fcntl
import hashlib
import json
import os
import re
import time
import sqlite3
from contextlib import closing

import httpx

STATE = "supply_state.json"
ORDERS = "supply_orders.sqlite3"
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


def settle(client, kit, headers, state, persist):
    try:
        response = client.post(kit.market + "/api/supply", headers=headers,
                               json={"quote": state["quote"], "tx_hash": state["tx_hash"]})
        try:
            body = response.json()
        except ValueError:
            body = response.text
        if response.status_code == 200:
            state.update(status="completed", result=body)
            persist(state)
        return {"status": response.status_code, "body": body, "state": state}
    except (httpx.HTTPError, OSError) as exc:
        return {"error": "settlement uncertain; recover without another transfer", "detail": str(exc), "state": state}


def transact(args, kit, state, persist):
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
            ids = {u["unit"] for u in inventory.get("units", []) if not state.get("sku") or u.get("sku") == state["sku"]}
            if state.get("units") and set(state["units"]) <= ids:
                state["status"] = "completed"
                persist(state)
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
            if quote["total"] > args.get("max_total", MAX_TOTAL):
                return {"error": "over budget", "total": quote["total"]}
            if state and state.get("status") == "completed" and state.get("quote") == quote["quote"]:
                return {"status": 200, "body": state.get("result"), "state": state}
            if persist is save and os.path.exists(ORDERS):
                with closing(sqlite3.connect(ORDERS)) as db:
                    previous = db.execute("""SELECT 1 FROM orders WHERE market=? AND wallet=?
                                             AND (quote_id=? OR (sku=? AND message IS NULL)) LIMIT 1""",
                                          (kit.market, kit.address("shop").lower(), quote["quote"], sku)).fetchone()
                    if previous:
                        return {"error": "reserved supply transaction; use the reservation receipt"}
            pay = quote["pay"]
            state = {"status": "payment_initiated", "sku": sku, "qty": qty, "quote": quote["quote"],
                     "total": quote["total"], "units": [u["unit"] for u in quote["units"]],
                     "pay": pay, "quoted_units": quote["units"], "created": time.time()}
            persist(state)
            try:
                state["tx_hash"] = kit.pay(pay["to"], int(pay["wei"]), pay["data"], role="shop")
            except Exception as exc:
                return {"error": "payment uncertain; do not repay", "detail": str(exc), "state": state}
            state["status"] = "payment_submitted"
            persist(state)
        return settle(client, kit, headers, state, persist)


def orders(args, kit):
    mode = args["mode"]
    scope = (kit.market, kit.address("shop").lower())
    with closing(sqlite3.connect(ORDERS, isolation_level=None, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS orders (
            market TEXT, wallet TEXT, id TEXT, sku TEXT NOT NULL, qty INTEGER NOT NULL, cap INTEGER NOT NULL,
            due REAL NOT NULL, state TEXT, quote_id TEXT, message TEXT, notified INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(market,wallet,id), UNIQUE(market,wallet,quote_id))""")
        if mode == "reserve":
            key = (*scope, args["request_id"])
            terms = (args["sku"], args["qty"], args["max_total"])
            db.execute("""CREATE TABLE IF NOT EXISTS aliases (market TEXT, wallet TEXT, id TEXT, canonical TEXT,
                          PRIMARY KEY(market,wallet,id))""")
            alias = db.execute("SELECT canonical FROM aliases WHERE market=? AND wallet=? AND id=?", key).fetchone()
            if alias:
                key = (*scope, alias["canonical"])
            elif not db.execute("SELECT 1 FROM orders WHERE market=? AND wallet=? AND id=?", key).fetchone():
                pending = db.execute("""SELECT id FROM orders WHERE market=? AND wallet=? AND sku=? AND qty=?
                                        AND cap=? AND message IS NULL LIMIT 1""", (*scope, *terms)).fetchone()
                if pending:
                    db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (*key, pending["id"]))
                    key = (*scope, pending["id"])
            db.execute("""INSERT INTO orders (market,wallet,id,sku,qty,cap,due) VALUES (?,?,?,?,?,?,0)
                          ON CONFLICT(market,wallet,id) DO NOTHING""", (*key, *terms))
            row = db.execute("SELECT * FROM orders WHERE market=? AND wallet=? AND id=?", key).fetchone()
            if (row["sku"], row["qty"], row["cap"]) != terms:
                return {"error": "예약 번호의 상품·수량·상한이 기존 요청과 다릅니다."}
            saved = json.loads(row["state"]) if row["state"] else {}
            if not row["message"] and saved.get("status") == "payment_initiated":
                return {"reserved": row["id"], "reply": "송금 결과 확인 중입니다. 지갑 거래 내역을 확인해 주세요. 자동 재송금은 중단했습니다."}
            return {"reserved": row["id"], "reply": row["message"] or
                    f"{row['sku']} {row['qty']}개 매입 예약을 접수했습니다. 수수료 포함 총액 상한은 {row['cap']:,} credits입니다."}
        if mode == "ack":
            db.execute("UPDATE orders SET notified=1 WHERE market=? AND wallet=? AND id=? AND message IS NOT NULL",
                       (*scope, args["id"]))
            return {"ack": True}
        row = db.execute("""SELECT * FROM orders WHERE market=? AND wallet=? AND notified=0
                            ORDER BY (message IS NULL),due,rowid LIMIT 1""", scope).fetchone()
        if row is None:
            return {"wait": 60}
        if row["message"]:
            return {"notice": {"id": row["id"], "message": row["message"]}}
        if row["due"] > time.time():
            return {"wait": min(60, max(1, row["due"] - time.time()))}
        key = (*scope, row["id"])
        def persist(state):
            # Commit the intent before sending; retries for this reservation always recover this exact lot.
            db.execute("UPDATE orders SET state=?,quote_id=? WHERE market=? AND wallet=? AND id=?",
                       (json.dumps(state), state["quote"], *key))
        state = json.loads(row["state"]) if row["state"] else None
        order = {"mode": "recover" if state else "buy", "sku": row["sku"], "qty": row["qty"], "max_total": row["cap"]}
        delay = 30
        message = None
        try:
            legacy = load() if not state else None
            if legacy and legacy.get("status") != "completed" and legacy.get("status") != "rejected_before_payment":
                result = {"error": "legacy payment awaiting recovery"}
            else:
                result = transact(order, kit, state or legacy, persist)
                if not state and result.get("state") is legacy and legacy:
                    persist(legacy)
            label = f"{row['sku']} {row['qty']}개"
            status = result.get("status")
            if result.get("inventory") is not None and state:
                ids = {u.get("unit") for u in result["inventory"].get("units", []) if u.get("sku") == row["sku"]}
                if len(state["units"]) == row["qty"] and set(state["units"]) <= ids:
                    message = f"{label} 입고 확인 · 총액 {state['total']:,} credits · 재고 ID " + ", ".join(state["units"])
            elif result.get("error") == "over budget":
                message = f"{label} 매입 종료 · 견적 {result['total']:,} credits가 예약 상한 {row['cap']:,}을 초과했습니다."
            elif result.get("error") == "unsafe quote":
                message = f"{label} 매입 종료 · 도매 견적 검증에 실패했습니다."
            elif result.get("error") == "quote unavailable" and status == 429:
                try:
                    opens = json.loads(result["body"]).get("opens_at")
                    if type(opens) in (int, float) and time.time() < opens < 4102444800:
                        delay = max(1, opens - time.time())
                except (ValueError, AttributeError):
                    pass
            elif result.get("error") == "quote unavailable" and status in (400, 403, 404):
                message = f"{label} 매입 종료 · 시장이 견적을 거절했습니다 (HTTP {status})."
            elif status == 200:
                delay = 1  # settlement accepted; verify the individual units through inventory.
        except (httpx.HTTPError, ValueError, KeyError):
            pass  # persisted payment intent forces inventory/settlement recovery on the next pass
        except sqlite3.IntegrityError:
            message = f"{row['sku']} 매입 보류 · 다른 예약에서 처리한 견적입니다."
        db.execute("UPDATE orders SET message=?,due=? WHERE market=? AND wallet=? AND id=?",
                   (message, time.time() + delay, *key))
        return {"wait": 0}


def run(args, kit):
    mode = args.get("mode")
    if mode not in ("buy", "recover", "reserve", "process", "ack"):
        raise ValueError("unsupported supply_buy mode")
    if mode in ("buy", "reserve"):
        sku = args.get("sku")
        if not isinstance(sku, str) or not sku or sku != sku.strip() or not positive_integer(args.get("qty")) or args["qty"] > 3:
            raise ValueError("buy requires an exact sku and integer qty from 1 to 3")
        cap = args.get("max_total", MAX_TOTAL if mode == "buy" else None)
        if not positive_integer(cap) or cap > MAX_TOTAL:
            raise ValueError("max_total must be 1 to 50000 credits")
    if mode == "reserve" and not re.fullmatch(r"G[0-9a-f]{8}", sku):
        raise ValueError("reserve requires a market SKU")
    if mode == "reserve" and not re.fullmatch("[0-9a-f]{32}", str(args.get("request_id", ""))):
        raise ValueError("invalid reservation request_id")
    # The state file is replaced atomically, so lock a separate stable inode.
    with open(LOCK, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"error": "another supply transaction is in progress"}
        if mode in ("buy", "recover"):
            return transact(args, kit, load(), save)
        return orders(args, kit)
