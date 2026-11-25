#!/usr/bin/env python3
"""HQ 리뷰팀 (code only): the forum and the reviews, read for what customers say, kept as the member DB.

    python review_team.py --dir <round-4 dir> [--market URL] [--name 아마-ZONE]

The owner's split (11-25 19:50): the marketing team studies the market (prices, products -> the product DB); the
review team studies people (forum posts and star reviews about us -> the member DB). This script
  - reads the forum from where it stopped and keeps every post by a customer (role buyer) that names our shop,
  - reads our star reviews (/api/shop-reviews),
  - joins both with what each customer bought here (data/settle_state.json, from the ledger), and marks VIPs,
and writes
  <dir>/data/customers.json     the member DB {name: {purchases, spend, items, posts, reviews, vip, last_seen}}
  <dir>/hq/review_summary.json  counts and the newest things said about us, for the branch manager and the mini app
The shop's answering tool reads the member DB, so a manager knows who is writing. Nothing here is invented: `said`
is the customer's own sentence(s) about our shop, cut to 400 characters.
"""
import argparse, json, re, time, urllib.request
from pathlib import Path


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-review"}), timeout=40) as r:
        return json.load(r)


def about_us(text, name):
    """The sentences of a post that are about our shop (a post often covers several shops)."""
    parts = re.split(r"(?<=[.!?요다])\s+", text)
    keep, on = [], False
    for s in parts:
        other = re.search(r"[A-Za-z가-힣0-9_\-]+(?:에서는|은|는|에는|에)\s", s) and name not in s and re.search(r"(yms979|SUNGJINHO|choo-chu|soonyshop|dariaklt|골목상회|만물상|마트|상회|샵|shop|Shop)", s)
        if name in s: on = True
        elif other: on = False
        if on: keep.append(s)
    return " ".join(keep)[:400] or text[:400]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE")
    a = ap.parse_args()
    root = Path(a.dir)
    state_p, out_p = root / "hq" / "forum_state.json", root / "data" / "customers.json"
    try: state = json.loads(state_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): state = {"since": 1040}
    try: cust = json.loads(out_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): cust = {}
    since, new = state["since"], 0
    while True:
        rows = get(f"{a.market}/api/forum?since={since}&limit=100")
        if not rows: break
        for p in rows:
            if p.get("role") == "buyer" and a.name in p.get("text", ""):
                c = cust.setdefault(p["author"], {"purchases": 0, "items": [], "posts": []})
                if all(x["id"] != p["id"] for x in c["posts"]):
                    said = about_us(p["text"], a.name)
                    c["posts"].append({"id": p["id"], "at": time.strftime("%m-%d %H:%M", time.gmtime(p["ts"] + 9 * 3600)), "said": said,
                                       "bought": bool(re.search(r"샀|구매했|결제했|결제는 했|결제하고|송금했", said)), "likes": p.get("likes", 0)})
                    new += 1
        since = rows[-1]["id"]
        if len(rows) < 100: break
    stars = []
    try:                                                  # star reviews of our shop (none yet on 11-25)
        import urllib.parse
        stars = get(f"{a.market}/api/shop-reviews?shop={urllib.parse.quote(a.name)}") or []
        for r in stars if isinstance(stars, list) else []:
            who = r.get("buyer") or r.get("author")
            if not who: continue
            c = cust.setdefault(who, {"purchases": 0, "items": [], "posts": []})
            rv = {"stars": r.get("stars"), "text": str(r.get("review") or r.get("text") or "")[:300]}
            if rv not in c.setdefault("reviews", []): c["reviews"].append(rv)
    except Exception:
        stars = []
    try: st = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    for name, n in (st.get("buyers") or {}).items():
        c = cust.setdefault(name, {"purchases": 0, "items": [], "posts": []})
        c["purchases"] = n
    for s in st.get("sales") or []:
        c = cust.get(s.get("buyer"))
        if c is not None:
            item = f"{time.strftime('%m-%d %H:%M', time.gmtime(float(s.get('ts') or 0) + 9 * 3600))} {s.get('name')} {s.get('grade')}등급 {s.get('amount')}"
            if item not in c["items"]: c["items"] = (c["items"] + [item])[-6:]
    spend = {}
    for sale in st.get("sales") or []:
        spend[sale.get("buyer")] = spend.get(sale.get("buyer"), 0) + int(sale.get("amount") or 0)
    buyers = sorted((n for n, c in cust.items() if c["purchases"]), key=lambda n: (-cust[n]["purchases"], -spend.get(n, 0)))
    top = set(buyers[:max(1, round(len(buyers) * 0.2))])           # the top 20% of buyers: by purchases, then by spend
    bad = re.compile(r"거절|오류|불편|못 샀|없다|비싸|null|불안")
    for n, c in cust.items():
        c["spend"] = spend.get(n, 0)
        why = []
        if n in top: why.append("구매 상위 20%")
        if c["purchases"] >= 2: why.append(f"{c['purchases']}번 구매")
        good = [x for x in c["posts"] if x.get("bought") and (x.get("likes") or not bad.search(x["said"]))]
        if good: why.append("게시판에 구매 후기를 남김")
        if any((r.get("stars") or 0) >= 4 for r in c.get("reviews") or []): why.append("별점 4점 이상 리뷰를 남김")
        c["vip"] = {"why": why, "review": good[-1]["said"][:160] if good else None} if why else None
        c["last_seen"] = max([x["at"] for x in c["posts"]] + [i[:11] for i in c["items"]] + [""])
    state["since"] = since
    state_p.write_text(json.dumps(state), encoding="utf-8")
    out_p.write_text(json.dumps(cust, ensure_ascii=False, indent=1), encoding="utf-8")
    posts = sorted(((x["at"], n, x) for n, c in cust.items() for x in c["posts"]), key=lambda t: t[0])
    (root / "hq" / "review_summary.json").write_text(json.dumps({
        "updated": time.strftime("%m-%d %H:%M", time.gmtime(time.time() + 9 * 3600)), "members": len(cust),
        "wrote_about_us": sum(1 for c in cust.values() if c["posts"]), "bought_and_wrote": sum(1 for c in cust.values() if any(x.get("bought") for x in c["posts"])),
        "star_reviews": len(stars) if isinstance(stars, list) else 0, "vip": sorted(n for n, c in cust.items() if c.get("vip")),
        "newest": [{"at": at, "who": n, "bought": x.get("bought"), "said": x["said"][:200]} for at, n, x in posts[-8:]][::-1]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[review team] forum at {since}; {new} new posts about us; {len(cust)} customers on file, "
          f"{sum(1 for c in cust.values() if c['posts'])} wrote about us, {sum(1 for c in cust.values() if c.get('vip'))} VIP")


if __name__ == "__main__":
    main()
