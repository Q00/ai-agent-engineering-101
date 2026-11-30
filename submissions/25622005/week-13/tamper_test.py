# Tampers with copies of the trade log and asks verify_log.py whether it notices.
# The submitted log is only read. Each case runs twice: with the log alone, and with the published head hash.
#   python tamper_test.py [path]
import copy, json, os, subprocess, sys, tempfile
from mock_payment import FEE_RATE, auth_tag, digest

HERE = os.path.dirname(os.path.abspath(__file__))


def rechain(log):
    # What a careful forger does after an edit: recompute every record hash so the chain is consistent again.
    for i, rec in enumerate(log):
        rec["seq"] = i + 1
        rec["prev"] = log[i - 1]["record_hash"] if i else None
        rec.pop("record_hash", None)
        rec["record_hash"] = digest(rec)
    return log


def retag(event):
    event.pop("platform_auth_tag", None)
    event["platform_auth_tag"] = auth_tag(event)


def step(log, name, n=0):
    return [r for r in log if r["step"] == name][n]["data"]


# --- edits that leave the stored hashes alone ---
def seller_gets_more(log): step(log, "settlement")["entries"][1]["delta"] += 400
def cheaper_contract(log): step(log, "contract")["body"]["offer"]["total"] = 1925
def other_reason(log): step(log, "refund_request")["reason"] = "the rice was spoiled"
def drop_request(log): del log[5]
def swap_refund_and_request(log): log[5], log[6] = log[6], log[5]
def bad_receipt_tag(log): step(log, "event")["event"]["platform_auth_tag"] = "0" * 64

# --- edits followed by rechain(): the chain is consistent, the content is not ---
def seller_gets_more_r(log): seller_gets_more(log); rechain(log)
def skim_fee_r(log):
    e = step(log, "settlement")["entries"]; e[1]["delta"] -= 100; e[2]["delta"] += 100
    b = step(log, "settlement")["balances"]; b["seller"] -= 100; b["platform"] += 100
    rechain(log)
def receipt_amount_r(log): step(log, "event")["event"]["amount"] = 1925; rechain(log)
def contract_total_r(log):
    c = step(log, "contract"); c["body"]["offer"]["total"] = 1925; c["hash"] = digest(c["body"]); rechain(log)
def negotiation_text_r(log): step(log, "negotiation")["turns"][1]["text"] += " 10개 주세요."; rechain(log)
def mandate_r(log): step(log, "routing")["mandate"]["auto_limit"] = 100; rechain(log)
def refund_keeps_fee_r(log):
    e = step(log, "refund")["entries"]; e[1]["delta"] -= 358; e[2]["delta"] = 0
    b = step(log, "refund")["balances"]; b["seller"] -= 358; b["platform"] += 358
    rechain(log)
def refund_without_request_r(log): del log[5]; rechain(log)
def second_refund_r(log): log.insert(7, copy.deepcopy(log[6])); rechain(log)

# --- whole-log forgeries with the demo key, which is public ---
def cut_off_refund(log): del log[5:]          # no edit at all: the refund simply never happened
def downgrade_to_no_request(log):
    # Drops the request and relabels the refund as the older log format (settled -> refunded directly).
    del log[5]
    d = step(log, "refund"); d["from_state"] = "settled"; d.pop("request_record_seq")
    step(log, "event", 1)["event"].pop("refunds_receipt_auth_tag"); retag(step(log, "event", 1)["event"])
    rechain(log)
def forge_everything(log, total=1925):
    # Rewrites the price everywhere, recomputes the contract hash, every tag and the chain.
    fee = round(total * FEE_RATE)
    moves = {"user": -total, "seller": total - fee, "platform": fee}
    step(log, "negotiation")["agreement"]["total"] = total
    c = step(log, "contract"); c["body"]["offer"]["total"] = total; c["hash"] = digest(c["body"])
    c["auth_tags"] = {p: auth_tag({"party": p, "contract_hash": c["hash"]}) for p in ("user", "seller")}
    r = step(log, "routing"); r["amount"] = total; r["contract_hash"] = c["hash"]
    s = step(log, "settlement"); s["balances"] = dict(moves)
    for e in s["entries"]: e["delta"] = moves[e["acct"]]
    pay = step(log, "event")["event"]; pay.update(amount=total, fee=fee, contract_hash=c["hash"]); retag(pay)
    q = step(log, "refund_request"); q["amount"] = total; q["receipt_auth_tag"] = pay["platform_auth_tag"]
    for e in step(log, "refund")["entries"]: e["delta"] = -moves[e["acct"]]
    back = step(log, "event", 1)["event"]
    back.update(amount=total, fee=fee, contract_hash=c["hash"], refunds_receipt_auth_tag=pay["platform_auth_tag"]); retag(back)
    rechain(log)


CASES = [
    ("A1 seller entry +400", seller_gets_more),
    ("A2 contract total 11,925 -> 1,925", cheaper_contract),
    ("A3 refund reason reworded", other_reason),
    ("A4 refund request line deleted", drop_request),
    ("A5 refund and request swapped", swap_refund_and_request),
    ("A6 receipt tag replaced", bad_receipt_tag),
    ("B1 seller entry +400, rechained", seller_gets_more_r),
    ("B2 100 moved from seller to platform, rechained", skim_fee_r),
    ("B3 receipt amount 1,925, rechained", receipt_amount_r),
    ("B4 contract total 1,925 + new contract hash, rechained", contract_total_r),
    ("B5 negotiation turn extended, rechained", negotiation_text_r),
    ("B6 mandate auto_limit 100 in the routing record, rechained", mandate_r),
    ("B7 refund leaves the fee with the platform, rechained", refund_keeps_fee_r),
    ("B8 refund without its request, rechained", refund_without_request_r),
    ("B9 refund entered twice, rechained", second_refund_r),
    ("C1 log cut after record 5 (refund hidden)", cut_off_refund),
    ("C2 price 1,925 everywhere, all hashes and tags recomputed", forge_everything),
    ("C3 refund request removed and the refund relabelled as the older format", downgrade_to_no_request),
]


def verify(path, head=None):
    cmd = [sys.executable, os.path.join(HERE, "verify_log.py"), path] + (["--head", head] if head else [])
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=HERE)
    fails = [l[6:].split(":")[0] for l in p.stdout.splitlines() if l.startswith("FAIL")]
    if p.returncode and not fails:
        fails = ["crashed: " + (p.stderr.strip().splitlines() or ["?"])[-1]]
    return p.returncode != 0, fails


def main(path):
    original = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    head = original[-1]["record_hash"]
    print(f"log {os.path.relpath(path, HERE)}, {len(original)} records, head {head}")
    caught, first = verify(path, head)
    print(f"untouched log: {'FAIL' if caught else 'PASS'}\n")
    missed_alone = missed_head = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, edit in CASES:
            log = copy.deepcopy(original)
            edit(log)
            f = os.path.join(tmp, "tampered.jsonl")
            with open(f, "w", encoding="utf-8") as out:
                out.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in log)
            alone, why = verify(f)
            with_head, why_head = verify(f, head)
            missed_alone += not alone
            missed_head += not with_head
            print(f"{'CAUGHT' if alone else 'MISSED'} | {'CAUGHT' if with_head else 'MISSED'} | {name}")
            print(f"         first failing check: {(why or why_head or ['-'])[0]}")
    n = len(CASES)
    print(f"\nlog alone: {n - missed_alone}/{n} caught.  with the published head: {n - missed_head}/{n} caught.")
    sys.exit(0 if missed_head == 0 else 1)


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "logs", "trade-3.jsonl"))
