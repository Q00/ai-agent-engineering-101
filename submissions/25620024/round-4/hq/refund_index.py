"""12-12 (diagnosis approval (B)): one full scan of the market ledger for unsettledrefund.

Five refunds timed out (~90 s) scanning the ledger from their 12-07 payments to now. This walks the whole ledger once, from
seq 0, and writes data/refund_index.json: head_seq / head_ts (where the scan stopped) and every open settle's tx_hash (any
shop). unsettledrefund then takes settles up to head_seq from the file and scans live only after it. A sealed settle of one
of our shops carries no tx_hash here (it needs a signed lookup), so if one is found the file is not written and the tool keeps
scanning the full ledger. Run by hand, once; no cron.
    sudo -u market python3 hq/refund_index.py --dir $D
"""
import argparse, json, os, time, urllib.request

MARKET = "https://market.ourolabs.ai"


def build(pages, urls):
    """pages: lists of ledger entries in order. Returns the index dict, or None when one of our settles is sealed."""
    hashes, head, head_ts, own_sealed = set(), 0, 0.0, 0
    for batch in pages:
        for e in batch:
            head, head_ts = max(head, int(e["seq"])), float(e.get("ts") or head_ts)
            if e.get("kind") != "settle": continue
            d = e.get("data") or {}
            if d.get("sealed"):
                if str(d.get("shop", "")).rstrip("/") in urls: own_sealed += 1
                continue
            h = str(d.get("tx_hash") or "")
            if len(h) == 66 and h.startswith("0x"): hashes.add(h.lower())
    if own_sealed: return None
    return {"v": 1, "from_seq": 0, "head_seq": head, "head_ts": head_ts, "own_sealed": 0, "hashes": sorted(hashes),
            "built_at": time.strftime("%m-%d %H:%M", time.gmtime(time.time() + 9 * 3600))}


_u = {"https://ours"}
_p = [[{"seq": 1, "ts": 1, "kind": "settle", "data": {"tx_hash": "0x" + "a" * 64, "shop": "https://x"}},
       {"seq": 2, "ts": 2, "kind": "settle", "data": {"sealed": "z", "shop": "https://other"}}],
      [{"seq": 3, "ts": 3, "kind": "transfer", "data": {}}]]
_i = build(_p, _u)
assert _i["head_seq"] == 3 and _i["hashes"] == ["0x" + "a" * 64] and _i["own_sealed"] == 0
assert build(_p + [[{"seq": 4, "ts": 4, "kind": "settle", "data": {"sealed": "z", "shop": "https://ours/"}}]], _u) is None


def pages():
    after = 0
    while True:
        batch = json.load(urllib.request.urlopen(f"{MARKET}/api/ledger?after={after}", timeout=30))
        if not isinstance(batch, list): raise ValueError("ledger format")
        if not batch: return
        yield batch
        nxt = max(int(e["seq"]) for e in batch)
        if nxt <= after: raise ValueError("ledger pagination")
        after = nxt
        if len(batch) < 500: return


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); a = ap.parse_args()
    os.chdir(a.dir)
    urls = {u.rstrip("/") for u in json.load(open("data/settle_state.json", encoding="utf-8"))["urls"]}
    ix = build(pages(), urls)
    if ix is None: print("one of our settles is sealed: index not written, the tool keeps the full scan"); return
    tmp = "data/refund_index.json.tmp"
    json.dump(ix, open(tmp, "w", encoding="utf-8")); os.replace(tmp, "data/refund_index.json")
    print(f"refund_index: head_seq {ix['head_seq']}, {len(ix['hashes'])} settle hashes, built {ix['built_at']}")


if __name__ == "__main__":
    main()
