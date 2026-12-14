"""12-12 (diagnosis): catch a checkout paid twice. All 8 unsettled refunds since 11-25 were one pattern: item 1 settled, then
seconds later the same buyer sent the same amount again (buy() reused the reply's one checkout for item 2); the market refused
it (unit_in_stock) after the transfer. Runs inside the 20-minute marketing_prices job, right after metrics (no new timer).

Incoming transfers to the shop wallet: the Maroo explorer (blockscout v2). Our settles: the market ledger after a cursor.
A transfer older than 3 minutes that no settle names, from a sender whose settled transfer of the same value came 0-60 s
before it, is a double payment. For each new one: a 'refund_due' line in data/book.jsonl (not 'refund_pending': that line
would make unsettledrefund refuse the refund), a care 'say' note for the customer, and a message to the branch manager to raise
"[승인 요청 #환불-<buyer>-<amount>]". Nothing is sent: the refund stays the owner's approval -> unsettledrefund.
    sudo -u market python3 hq/double_pay.py --dir $D [--dry]
"""
import argparse, json, os, time, urllib.request
from datetime import datetime
from pathlib import Path

SHOP = "0xa07f2b39d300f9d3cd6212ca3a97f95c320a2b2c"
EXPLORER = f"https://explorer-testnet.maroo.io/blockscout/api/v2/addresses/{SHOP}/transactions?filter=to"
MARKET = "https://market.ourolabs.ai"
SAY = "같은 결제서로 두 번 송금되어 두 번째 금액은 정산되지 않았습니다. 사장님 확인 뒤 돌려드립니다."


def find_doubles(incoming, settled, now, gap=60, settle_wait=180):
    """incoming: [{hash, from, credits, ts}]; settled: {tx_hash: buyer}. -> [(second, first, buyer)]."""
    out = []
    for t in incoming:
        if t["hash"] in settled or now - t["ts"] < settle_wait: continue
        firsts = [f for f in incoming if f["hash"] in settled and f["from"] == t["from"] and f["credits"] == t["credits"]
                  and 0 <= t["ts"] - f["ts"] <= gap]
        if firsts: out.append((t, firsts[-1], settled[firsts[-1]["hash"]]))
    return out


_a = {"hash": "0xa", "from": "0x1", "credits": 3313, "ts": 1000}
_b = {"hash": "0xb", "from": "0x1", "credits": 3313, "ts": 1005}
_c = {"hash": "0xc", "from": "0x2", "credits": 3313, "ts": 1006}        # another sender: not a double
_d = {"hash": "0xd", "from": "0x1", "credits": 3313, "ts": 1200}        # 200 s later: a new purchase, not a double
assert find_doubles([_a, _b, _c, _d], {"0xa": "김소심"}, 2000) == [(_b, _a, "김소심")]
assert find_doubles([_a, _b], {"0xa": "x"}, 1100) == []                  # under 3 minutes: the settle may still come
assert find_doubles([_a, _b], {"0xa": "x", "0xb": "x"}, 2000) == []      # both settled: two real buys


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"accept": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.load(r)


def incoming_since(since):
    out, url = [], EXPLORER
    for _ in range(8):                                    # 50 a page; 8 pages cover hours of sales
        d = get(url)
        for x in d.get("items") or []:
            ts = datetime.fromisoformat(x["timestamp"].replace("Z", "+00:00")).timestamp()
            if ts < since: return out
            if x.get("status") == "ok" and int(x.get("value") or 0) > 0:
                out.append({"hash": x["hash"].lower(), "from": x["from"]["hash"].lower(), "credits": round(int(x["value"]) / 1e15), "ts": ts})
        nxt = d.get("next_page_params")
        if not nxt: return out
        url = EXPLORER + "&" + "&".join(f"{k}={v}" for k, v in nxt.items() if k != "filter")
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--dry", action="store_true")
    ap.add_argument("--app", default="http://127.0.0.1:8800"); a = ap.parse_args()
    root = Path(a.dir); now = time.time(); sp = root / "hq" / "double_pay.json"
    try: st = json.loads(sp.read_text(encoding="utf-8"))
    except Exception: st = {}
    if not st.get("after"):
        try: st["after"] = int(json.loads((root / "data" / "refund_index.json").read_text(encoding="utf-8"))["head_seq"])
        except Exception: st["after"] = 0
    if not st["after"]: print("double_pay: no ledger cursor (data/refund_index.json), skipped"); return
    urls = {u.rstrip("/") for u in json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))["urls"]}
    settled = {h: b for h, b, t in st.get("settled", []) if t > now - 6 * 3600}
    settled_ts = {h: t for h, b, t in st.get("settled", []) if t > now - 6 * 3600}
    after = st["after"]
    for _ in range(40):
        batch = get(f"{MARKET}/api/ledger?after={after}")
        for e in batch:
            d = e.get("data") or {}
            if e.get("kind") == "settle" and str(d.get("shop", "")).rstrip("/") in urls and d.get("tx_hash"):
                settled[d["tx_hash"].lower()] = d.get("buyer") or "?"; settled_ts[d["tx_hash"].lower()] = float(e.get("ts") or now)
        if not batch: break
        after = max(int(e["seq"]) for e in batch)
        if len(batch) < 500: break
    inc = incoming_since(now - 3 * 3600)
    book = (root / "data" / "book.jsonl").read_text(encoding="utf-8")
    seen = set(st.get("seen", []))
    new = [x for x in find_doubles(inc, settled, now) if x[0]["hash"] not in seen and x[0]["hash"] not in book]
    for second, first, buyer in new:
        print(f"double_pay: {buyer} {second['credits']} {second['hash']} (first {first['hash'][:10]}, +{int(second['ts'] - first['ts'])} s)")
        if a.dry: continue
        with open(root / "data" / "book.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "refund_due", "why": "double_payment", "source_tx": second["hash"], "first_tx": first["hash"],
                                "buyer": buyer, "amount": second["credits"], "to": second["from"], "ts": int(now)}, ensure_ascii=False) + "\n")
        cp = root / "data" / "care.json"
        try: care = json.loads(cp.read_text(encoding="utf-8"))
        except Exception: care = {}
        care.setdefault(buyer, []).append({"ts": int(now), "kind": "say", "say": SAY, "by": "hq-double_pay"})
        tmp = cp.with_suffix(".json.tmp"); tmp.write_text(json.dumps(care, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, cp)
        text = (f"[본사-환불] 이중 송금 1건: {buyer}님이 같은 결제서로 {second['credits']:,}크레딧을 두 번 보냈고 두 번째는 정산되지 않았습니다 "
                f"(원 tx {second['hash']}, 첫 정산 tx {first['hash']}). 사장님께 '[승인 요청 #환불-{buyer}-{second['credits']}]'으로 올려 주세요. "
                f"승인 전에는 송금하지 않습니다. 승인되면 unsettledrefund approved=true로 한 번만 처리합니다.")
        try:
            key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
            req = urllib.request.Request(a.app + "/api/chat", data=json.dumps({"user": "본사-환불", "text": text}).encode(),
                                         headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
            urllib.request.urlopen(req, timeout=110).read()
        except Exception as e:
            print(f"double_pay: message not answered ({type(e).__name__}); the book line and care note are in")
        seen.add(second["hash"])
    if not a.dry:
        st.update(after=after, settled=[[h, settled[h], settled_ts.get(h, now)] for h in settled], seen=sorted(seen)[-200:], at=int(now))
        tmp = sp.with_suffix(".json.tmp"); tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, sp)
    print(f"double_pay: {len(inc)} incoming in 3 h, {len(settled)} settles in 6 h, {len(new)} new doubles")


if __name__ == "__main__":
    main()
