"""Week 13: check a transaction log from run.py using only the log, mandate.json and the lecture's mock_payment.py.

  python3 verify.py logs/transaction-o-e33a0fcaf8d0.jsonl            offline checks only (no network)
  python3 verify.py logs/transaction-o-e33a0fcaf8d0.jsonl --online   also the real sale on the public ledger and on Maroo

Offline: the lecture file is unchanged, the steps come in order, the contract hash, every platform_auth_tag, each
routing decision (recomputed from mandate.json), the fee, every ledger entry and balance, sum = 0 after settlement and
after the refund, the refund only appended (the settled entries are untouched), and the one-line balance check.
Online: the settle line on https://market.ourolabs.ai/api/ledger has the contract's order, amount and checkout hash,
and the tx on Maroo testnet succeeded, paid the shop's wallet, and carried the amount less the shop's fees.
Exit code 0 only when every check passed. A network failure is reported as BlockedByExternalChain, never as a pass.
"""
import hashlib, json, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mock_payment as mp                                    # noqa: E402
from run import mandate_check                                # noqa: E402  (the same published rule the run used)

LECTURE_SHA256 = "428a7f867e0d7e5a9a036aa465724ec571d642a43d06a0d9d76af06a6175b9a6"   # week-13.html's file, commit 6e56927
ORDER = ["negotiated", "contracted", "routed", "settled", "refund_requested", "refunded", "refund_check"]
MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
CREDIT_WEI, MARKET_FEE_BPS, NETWORK_FEE_CREDITS = 10 ** 15, 100, 420   # Round 4 kit: shop pays 1% + half the network fee

results = []
LABEL = ""                                                   # which run block is being checked, when there are several


def check(name, ok, detail=""):
    results.append((LABEL + name, bool(ok), detail))


def tagged(ev):
    body = {k: v for k, v in ev.items() if k != "platform_auth_tag"}
    return mp.auth_tag(body) == ev.get("platform_auth_tag")


def replay(entries):
    bal = {}
    for e in entries: bal[e["acct"]] = bal.get(e["acct"], 0) + e["delta"]
    return bal


def offline(rows, mandate):
    check("mock_payment.py is the lecture's file", hashlib.sha256((HERE / "mock_payment.py").read_bytes()).hexdigest() == LECTURE_SHA256)
    steps = [r["step"] for r in rows]
    check("steps in order", steps[:len(ORDER)] == ORDER, " -> ".join(steps))
    S = {r["step"]: r for r in rows[:len(ORDER)]}
    neg, con, rt, st, rf, rc = (S.get(k, {}) for k in ("negotiated", "contracted", "routed", "settled", "refunded", "refund_check"))
    body = con.get("body", {})
    check("contract schema", body.get("schema") == "meshkit.transaction-contract/v1")
    check("contract hash", mp.digest(body) == con.get("hash"), con.get("hash", ""))
    check("money is integers", all(isinstance(v, int) for v in (body["offer"]["unit_price"], body["offer"]["total"])))
    check("contract seals the agreement", body["agreement"]["agreed_price"] == neg["agreed_price"] == body["offer"]["total"]
          and body["agreement"]["first_price"] == neg["first_price"] and body["source"]["order"] == neg["order"])
    for r in rows:                                           # the real routing and the two demos
        if r["step"] != "routed": continue
        c = next(x for x in rows if x.get("body", {}).get("contract_id") == r["contract_id"])
        cc = {"body": c["body"], "hash": c["hash"]}
        why = mandate_check(mandate, cc, neg["at"])
        want = "reject" if why else mp.route_payment(cc, mandate)
        check(f"route {r['contract_id']} = {want}", r["decision"] == want and r["contract_hash"] == mp.digest(c["body"]))
        check(f"contract {r['contract_id']} auth_tags.platform", (c.get("auth_tags") or {}).get("platform") == mp.auth_tag(c["body"]))
        if want == "confirm": check(f"confirm {r['contract_id']} has the person's answer", r.get("human", {}).get("answer") in ("y", "n"))
    ev = st.get("event", {})
    fee = round(body["offer"]["total"] * mp.FEE_RATE)
    check("settled event refers to the contract", ev.get("schema") == "meshkit.transaction-event/v1" and ev.get("event") == "settled"
          and ev.get("contract_id") == body["contract_id"] and ev.get("contract_hash") == con["hash"])
    check("settled platform_auth_tag", tagged(ev))
    check("fee = round(total x FEE_RATE)", ev.get("fee") == fee, f"{fee}")
    moves = {e["acct"]: e["delta"] for e in st["entries"]}
    check("settlement entries", moves == {"user": -ev["amount"], "seller": ev["amount"] - fee, "platform": fee}, json.dumps(moves))
    check("settled balances = sum of entries", replay(st["entries"]) == st["balances"])
    check("sum = 0 after settlement", sum(e["delta"] for e in st["entries"]) == 0 == st["sum"])
    rev = rf.get("event", {})
    check("refund appends, removes nothing", rf["entries"][:len(st["entries"])] == st["entries"] and len(rf["entries"]) == 2 * len(st["entries"]))
    added = {e["acct"]: e["delta"] for e in rf["entries"][len(st["entries"]):]}
    check("refund entries are the opposite, same txn", added == {k: -v for k, v in moves.items()}
          and all(e["txn"] == body["contract_id"] for e in rf["entries"]))
    check("refunded event", rev.get("event") == "refunded" and rev.get("refund_of") == ev.get("platform_auth_tag")
          and rev.get("contract_hash") == con["hash"] and tagged(rev))
    after = replay(rf["entries"])
    check("sum = 0 after refund", sum(e["delta"] for e in rf["entries"]) == 0 == rf["sum"])
    check("refund check: seller and user back to before", after.get("seller") == rc["before"]["seller"] and after.get("user") == rc["before"]["user"]
          and rc["result"] is True, rc.get("line", ""))
    return body


def get(url, payload=None):
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload else None,
                                 headers={"content-type": "application/json", "user-agent": "week13-verify/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=20))


def online(body):
    src, amount = body["source"], body["offer"]["total"]
    tx = src.get("settle_tx_hash")
    try:
        after, row = 0, None                                 # find the settle line by order, page by page
        while row is None:
            page = get(f"{MARKET}/api/ledger?after={after}")
            if not page: break
            row = next((r for r in page if r.get("kind") == "settle" and (r.get("data") or {}).get("order") == src["order"]), None)
            after = page[-1]["seq"]
            if len(page) < 500: break
        d = (row or {}).get("data") or {}
        check("public ledger has the settle line", row is not None, f"seq {row and row['seq']}")
        check("ledger: amount and checkout hash", d.get("amount") == amount and d.get("checkout_hash") == src["checkout_hash"])
        if not tx:
            check("chain evidence", False, "no tx_hash on this settle line: no chain evidence"); return
        rc = get(RPC, {"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionReceipt", "params": [tx]})["result"]
        t = get(RPC, {"jsonrpc": "2.0", "id": 2, "method": "eth_getTransactionByHash", "params": [tx]})["result"]
        shops = get(f"{MARKET}/api/shops")["shops"]
        pub = next((s["pubkey"] for s in shops if s["name"] == body["parties"]["seller"]), "")
        net = amount - amount * MARKET_FEE_BPS // 10000 - NETWORK_FEE_CREDITS // 2
        check("Maroo tx succeeded", rc and rc.get("status") == "0x1", f"block {int(rc['blockNumber'], 16) if rc else '-'}")
        check("Maroo tx paid the shop's wallet", t and t.get("to", "").lower() == pub.lower(), pub)
        check("Maroo value = amount - shop fees", t and int(t["value"], 16) == net * CREDIT_WEI,
              f"{int(t['value'], 16) // CREDIT_WEI if t else '-'} vs {net} ({amount} - 1% - {NETWORK_FEE_CREDITS}/2)")
        print(f"  explorer: https://explorer-testnet.maroo.io/tx/{tx}")
    except Exception as e:                                   # the chain or the market did not answer: not a pass
        check("online checks", False, f"BlockedByExternalChain: {type(e).__name__}: {e}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    log = Path(args[0] if args else HERE / "logs" / "transaction-o-e33a0fcaf8d0.jsonl")
    rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    mandate = json.loads((HERE / "mandate.json").read_text(encoding="utf-8"))
    # one block per run: each starts at a run_started line; lines before the first one are the single run written
    # before run.py appended (the 09:13 submitted run). Every block is checked on its own.
    blocks, cur = [], []
    for r in rows:
        if r["step"] == "run_started":
            if cur: blocks.append(cur)
            cur = [r]
        else:
            cur.append(r)
    if cur: blocks.append(cur)
    global LABEL
    for b in blocks:
        LABEL = (b[0]["run_id"] if b[0]["step"] == "run_started" else "run-before-append") + ": " if len(blocks) > 1 else ""
        body = offline([r for r in b if r["step"] != "run_started"], mandate)
    LABEL = ""
    if "--online" in sys.argv: online(body)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    bad = sum(1 for _, ok, _ in results if not ok)
    print(f"{len(results) - bad}/{len(results)} passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
