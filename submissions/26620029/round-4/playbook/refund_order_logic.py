import hashlib, json, pathlib, time, httpx

M = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"
AUTO_MAX = 200000      # credits: above this, or above 20% of the balance, a person must approve first
REC = "state/refunds.json"


def rpc(method, params):
    r = httpx.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=15).json()
    return r.get("result")


def find_sale(order, max_pages):
    """Scan the public ledger backwards (500 rows a page) for this order's settle and broken entries."""
    last = httpx.get(f"{M}/api/ledger", params={"after": -1}, timeout=30).json()
    top = last[-1]["seq"] if last else 0
    settle = broken = None
    for k in range(1, max_pages + 1):
        rows = httpx.get(f"{M}/api/ledger", params={"after": max(top - 500 * k, 0)}, timeout=60).json()
        for e in rows[:500]:
            d = e.get("data") or {}
            if d.get("order") != order or e.get("round") != 4:
                continue
            if e["kind"] == "settle":
                settle = dict(d, ts=e["ts"], seq=e["seq"])
            elif e["kind"] == "broken":
                broken = dict(d, ts=e["ts"], seq=e["seq"])
        if settle or top - 500 * k <= 0:
            break
    return settle, broken


def decide(order, settle, broken, tx, receipt, me, balance, args):
    """Pure checks. Returns (refund credits, to address, reasons it is refused, ask_person)."""
    why = []
    if not settle:
        return 0, None, ["no settlement for this order on the Round 4 ledger"], False
    if not tx or (tx.get("hash") or "").lower() != (settle.get("tx_hash") or "").lower():
        why.append("the settlement's tx was not found on chain")
    elif (tx.get("to") or "").lower() != me.lower():
        why.append("that payment did not go to this shop's wallet")
    if receipt is not None and receipt.get("status") != "0x1":
        why.append("the original payment did not succeed")
    payer = (tx or {}).get("from")
    claimed = args.get("customer_address")
    if claimed and payer and claimed.lower() != payer.lower():
        why.append("the address the customer gave is not the one that paid")
    w = settle.get("warranty_hours") or 0
    if not broken:
        why.append("the ledger has no broken record for this order (not a warranty case: ask the person)")
    elif w <= 0 or (broken.get("hours_after_sale") or 0) > w:
        why.append(f"broke {broken.get('hours_after_sale')} h after sale, warranty {w} h (outside warranty: ask the person)")
    amount = int(settle.get("amount") or 0) - int(settle.get("shop_fee") or 0)   # what the shop actually received
    if amount <= 0:
        why.append("nothing to refund")
    if balance is not None and amount > balance - 1000:
        why.append(f"balance {balance} is too small for {amount}")
    ask = amount > AUTO_MAX or (balance is not None and amount > 0.2 * balance)
    if ask and not args.get("person_approved"):
        why.append("needs the person's approval in the mini app first (then call again with person_approved: true)")
    return amount, payer, why, ask


def run(args, kit):
    order = str(args.get("order", "")).strip()
    if not order.startswith("o-"):
        return {"ok": False, "why": ["give the order id (o-...) from the customer's receipt"]}
    rec_path = pathlib.Path("state/refunds.test.json" if kit.testing else REC)
    done = json.loads(rec_path.read_text()) if rec_path.exists() else {}
    if order in done:
        return {"ok": False, "already": done[order], "why": ["this order was already refunded (or a refund was started): never send twice"]}
    me = kit.address("shop")
    sim = args.get("simulate") if kit.testing else None      # only the test may feed ledger and chain data
    if sim:
        settle, broken, tx, receipt, balance = sim["settle"], sim.get("broken"), sim.get("tx"), sim.get("receipt"), sim.get("balance")
    else:
        settle, broken = find_sale(order, int(args.get("max_pages", 60)))
        tx = rpc("eth_getTransactionByHash", [settle["tx_hash"]]) if settle and settle.get("tx_hash") else None
        receipt = rpc("eth_getTransactionReceipt", [settle["tx_hash"]]) if tx else None
        balance = int(rpc("eth_getBalance", [me, "latest"]), 16) // 10**15
    amount, to, why, ask = decide(order, settle, broken, tx, receipt, me, balance, args)
    out = {"order": order, "refund": amount, "to": to, "balance": balance, "ask_person": ask,
           "warranty_hours": (settle or {}).get("warranty_hours"), "broken": bool(broken)}
    if why or args.get("dry_run"):
        return dict(out, ok=False if why else True, why=why, sent=False)
    try:
        credit_wei = int(httpx.get(f"{M}/api/chain", timeout=15).json()["credit_wei"])
    except Exception:
        credit_wei = 10**15
    done[order] = {"status": "sending", "refund": amount, "to": to, "ts": time.time()}
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    rec_path.write_text(json.dumps(done, ensure_ascii=False, indent=1))
    data = hashlib.sha256(f"refund:{order}".encode()).hexdigest()
    tx_hash = kit.pay(to, amount * credit_wei, data, role="shop")
    done[order] = dict(done[order], status="sent", tx_hash=tx_hash)
    rec_path.write_text(json.dumps(done, ensure_ascii=False, indent=1))
    return dict(out, ok=True, sent=True, tx_hash=tx_hash,
                reply=f"주문 {order} 환불 {amount:,} 크레딧을 결제하신 지갑으로 보냈습니다. tx {tx_hash}")
