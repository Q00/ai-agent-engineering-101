import json, os, time
CREDIT_WEI = 10**15

def _load(path):
    if not os.path.exists(path):
        return {"loans": []}
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def _save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def run(args, kit):
    path = args.get("ledger_path", "loan_ledger.json")
    borrower = str(args["borrower"])
    address = str(args["address"])
    principal = int(args["principal"])
    rate = float(args["rate"])
    days = int(args.get("days", 7))
    cap = int(args.get("max_outstanding", 1500))
    ledger = _load(path)
    loans = ledger["loans"]
    if any(l["borrower"] == borrower and l["status"] == "outstanding" for l in loans):
        return {"ok": False, "error": "borrower_already_outstanding"}
    outstanding = sum(l["principal"] for l in loans if l["status"] == "outstanding")
    if outstanding + principal > cap:
        return {"ok": False, "error": "cap_exceeded", "outstanding": outstanding, "cap": cap}
    now = int(time.time())
    tx_hash = kit.pay(address, principal * CREDIT_WEI, "0x", role="shop")
    loan = {"borrower": borrower, "address": address, "principal": principal, "rate": rate, "interest": round(principal * rate), "issued_at": now, "due_at": now + days * 86400, "status": "outstanding", "tx_hash": tx_hash}
    loans.append(loan)
    _save(path, ledger)
    return {"ok": True, "loan": loan}
