"""Re-check one run of logs/transactions.jsonl from the log alone (the last complete run, or --run <id>).

It recomputes every hash and tag, replays the ledger from the logged entries and the routing from the logged
mandate, and prints PASS or FAIL per check. Exit code 1 if anything fails.
Run:  python verify.py [--run <id>]
"""
import hmac, hashlib, json, sys
from pathlib import Path

import mock_payment as mp

HERE = Path(__file__).resolve().parent
PARTY_KEYS = {"buyer": b"week13-demo-buyer-key", "seller": b"week13-demo-seller-key"}   # same demo keys as deal.py
STEPS = ["1_agreement", "2_contract", "3_routing", "4_settlement", "5_event", "6_refund"]
results = []


def check(name, ok):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name)


def untagged(e):
    return {k: v for k, v in e.items() if k != "platform_auth_tag"}


def moves(entries):
    m = {}
    for e in entries:
        m[e["acct"]] = m.get(e["acct"], 0) + e["delta"]
    return m


def main():
    rows = [json.loads(x) for x in (HERE / "logs" / "transactions.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    runs = [r["run"] for r in rows if r["step"] == "6_refund"]
    run = sys.argv[sys.argv.index("--run") + 1] if "--run" in sys.argv else runs[-1]
    s = {r["step"]: r for r in rows if r["run"] == run}
    print(f"run {run}")
    check("1 five steps and the refund are all there, in order", [r["step"] for r in rows if r["run"] == run] == STEPS)

    agreement, c = s["1_agreement"]["agreement"], s["2_contract"]["contract"]
    body = c["body"]
    check("1 agreement: the last turn accepts the seller's last offer", agreement["turns"][-1].get("accept") == agreement["turns"][-2].get("offer") == agreement["price"])
    check("2 contract: schema is meshkit.transaction-contract/v1", body["schema"] == "meshkit.transaction-contract/v1")
    check("2 contract: hash == sha256(canonical(body))", c["hash"] == mp.digest(body))
    check("2 contract: body.agreement_hash matches the agreement", body["agreement_hash"] == mp.digest(agreement))
    check("2 contract: total = price x qty from the agreement", body["offer"]["total"] == agreement["price"] * agreement["qty"])
    check("2 contract: buyer and seller tags verify",
          all(hmac.compare_digest(c["auth_tags"][p], hmac.new(k, mp.canonical(body), hashlib.sha256).hexdigest()) for p, k in PARTY_KEYS.items()))

    r = s["3_routing"]
    check(f"3 routing: route_payment(contract, mandate) == {r['decision']!r}", mp.route_payment(c, r["mandate"]) == r["decision"])
    check("3 routing: the logged mandate is mandate.json", r["mandate"] == json.loads((HERE / "mandate.json").read_text(encoding="utf-8")))
    check("3 routing: an amount over auto_limit goes to 'confirm'", r["probe_over_limit"]["decision"] == "confirm")

    st, ev = s["4_settlement"], s["5_event"]["event"]
    amount, fee = body["offer"]["total"], round(body["offer"]["total"] * mp.FEE_RATE)
    check(f"4 settlement: entries are user -{amount:,}, seller +{amount - fee:,}, platform +{fee:,}",
          moves(st["entries"]) == {"user": -amount, "seller": amount - fee, "platform": fee})
    check("4 settlement: all entries carry the contract id", all(e["txn"] == body["contract_id"] for e in st["entries"]))
    check("4 settlement: the three balances sum to 0", sum(moves(st["entries"]).values()) == 0 == st["balances"]["sum"])
    check("5 event: schema is meshkit.transaction-event/v1, event 'settled'", ev["schema"] == "meshkit.transaction-event/v1" and ev["event"] == "settled")
    check("5 event: contract_id and contract_hash point at the contract", ev["contract_id"] == body["contract_id"] and ev["contract_hash"] == c["hash"])
    check("5 event: amount and fee match the contract", ev["amount"] == amount and ev["fee"] == fee)
    check("5 event: platform_auth_tag verifies", hmac.compare_digest(ev["platform_auth_tag"], mp.auth_tag(untagged(ev))))

    rf = s["6_refund"]
    old, new = st["entries"], rf["entries"]
    check("6 refund: earlier entries are unchanged (append-only)", new[:len(old)] == old)
    check("6 refund: the added entries are exactly the reverse, same txn id",
          moves(new[len(old):]) == {k: -v for k, v in moves(old).items()} and all(e["txn"] == body["contract_id"] for e in new[len(old):]))
    check("6 refund: the balances still sum to 0", sum(moves(new).values()) == 0 == rf["balances"]["sum"])
    check("6 refund: state settled -> refunded", st["state"] == "settled" and rf["state"] == "refunded")
    e2 = rf["event"]
    check("6 refund: refund event points at the contract and the settled event",
          e2["event"] == "refunded" and e2["contract_id"] == body["contract_id"] and e2["refunds_event"] == mp.digest(ev))
    check("6 refund: refund event platform_auth_tag verifies", hmac.compare_digest(e2["platform_auth_tag"], mp.auth_tag(untagged(e2))))
    before, final = st["balances_before"], moves(new)
    check(f"6 refund: seller {final.get('seller', 0):,} == before {before['seller']:,}, user {final.get('user', 0):,} == before {before['user']:,}",
          final.get("seller", 0) == before["seller"] and final.get("user", 0) == before["user"])

    print(f"{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
