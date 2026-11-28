#!/usr/bin/env python3
"""town_watch.py: who is in town right now and what they are thinking of buying (diagnosis 27, 11-29). Code only.

/api/village lists the 100 customers in town with one sentence of what is on their mind. The forum tells us what
customers missed an hour ago; this tells us what they came for now. Per product family (review_team's words):
people_now, whether we hold it, how many of them bought from us before -> hq/town_now.json. Counts only: no name and
no sentence of a customer is kept or posted. Also scores our own forum posts (hq/post_stats.jsonl): customers who asked
us for a family named in the post's first line within 15 minutes of it. Called from hq/lifeline.py every 5 minutes.
"""
import json, time, urllib.request
from pathlib import Path

import review_team


def now_in_town(root, market, now):
    with urllib.request.urlopen(urllib.request.Request(f"{market}/api/village", headers={"user-agent": "amazone-hq-town"}), timeout=20) as r: v = json.load(r)
    try: shelf = " ".join(str(x.get("name")) for x in json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", []))
    except (OSError, ValueError): shelf = ""
    try: buyers = set(json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("buyers") or {})
    except (OSError, ValueError): buyers = set()
    fam = {}
    for p in v.get("in_town") or []:
        text = review_team.NOT_IT.sub("", str(p.get("thinking") or ""))
        for f in {f for w, f in review_team.WORDS if w in text}:
            x = fam.setdefault(f, {"family": f, "people_now": 0, "our_past_buyers": 0, "in_stock_here": f in shelf})
            x["people_now"] += 1
            if p.get("name") in buyers: x["our_past_buyers"] += 1
    out = {"updated": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "in_town": len(v.get("in_town") or []),
           "wanting_to_come": v.get("wanting_to_come"), "market_day": v.get("market_day"), "payday": v.get("payday"), "part": v.get("part"),
           "by": "hq/town_watch.py: counts from the customers in town (/api/village thinking), no names kept",
           "families": sorted(fam.values(), key=lambda x: -x["people_now"])}
    (root / "hq" / "town_now.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def post_stats(root, now):
    """One line per forum post of ours, 15 minutes after it: the customers who came and asked for what its first line named."""
    sp = root / "hq" / "post_stats.jsonl"
    try: done = {json.loads(l)["ts"] for l in sp.read_text(encoding="utf-8").splitlines()}
    except (OSError, ValueError, KeyError): done = set()
    rows = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-600:] if '"forum_post"' in l]
    posts = [r for r in rows if r.get("type") == "forum_post" and now - 6 * 3600 < float(r["ts"]) < now - 900 and int(float(r["ts"])) not in done]
    if not posts: return
    visits = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-400:]]
    visits = [v for v in visits if v.get("from") not in ("운영자-점검", "test", "golden")]
    with open(sp, "a", encoding="utf-8") as f:
        for p in posts:
            t, head = float(p["ts"]), str(p.get("text") or "").split("\n")[0]
            fams = sorted({fm for w, fm in review_team.WORDS if w in head[:160]})
            after = [v for v in visits if t < v.get("ts", 0) < t + 900]
            f.write(json.dumps({"ts": int(t), "at": time.strftime("%m-%d %H:%M", time.gmtime(t + 9 * 3600)), "head_chars": len(head), "named_post": "님," in head[:12],
                                "families": fams, "visits_15m": len(after), "asked_15m": sum(1 for v in after if any(fm in str(v.get("text", "")) for fm in fams)),
                                "quoted_15m": sum(1 for v in after if v.get("result") == "quoted"), "head": head[:160]}, ensure_ascii=False) + "\n")


def run(root, market, now=None):
    now = now or time.time()
    out = now_in_town(Path(root), market, now)
    post_stats(Path(root), now)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--market", default="https://market.ourolabs.ai")
    a = ap.parse_args()
    o = run(a.dir, a.market)
    print(o["at"], o["in_town"], [(f["family"], f["people_now"], f["in_stock_here"], f["our_past_buyers"]) for f in o["families"][:12]])
