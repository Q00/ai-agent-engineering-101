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
  <dir>/data/care_hq.json       care notes: what went wrong for a customer (payment refused, empty certificate, dearer than
                                another shop), from their own post; the answering tool apologises and explains first
  <dir>/data/needs.json         the needs ledger: asked_us [word, times, customers] and forum [family, not found, put off by a
                                short shelf life, customers, example], six hours; the buy plan reads it
  <dir>/data/leads.json         customers who wrote, in the last 45 minutes, that they could not find something (any shop)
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


FAMILIES = ("계란", "달걀", "김치", "시금치", "쌈채소", "상추", "콩나물", "부추", "가자미", "고등어", "생선", "사과", "두부", "취나물", "나물",
            "귀리", "쌀", "두유", "우유", "요거트", "생수", "빵", "채소", "과일", "반찬")
WANT = re.compile(r"없다고|없어서|없었|못 샀|못 구|못 찾|찾았는데|찾고 있|찾는데|구하고|구합니다|필요한데|필요했|품절|재고가 없|다 떨어")
SHORT = re.compile(r"기한이? ?(짧|얼마 안|임박)|C등급|시간 남|오늘 안에")
GOT = re.compile(r"샀어요|샀습니다|샀고|구매했|결제했|결제는 했|결제 완료")


def wants(text):
    """Product families a customer looked for and did not get, from their own post: a sentence that names a family,
    says it was missing or not found, and does not say it was bought."""
    out = []
    for sent in re.split(r"(?<=[.!?요다])\s+", text):
        m = WANT.search(sent)
        if m and not GOT.search(sent):
            before = sent[:m.end()]                       # the thing that was missing is named before "없다고 / 못 샀"
            found = sorted(((before.rfind(f), f) for f in FAMILIES if f in before), reverse=True)
            if re.search(r"쌀밥|햇반|쌀국수|쌀과자", before): found = [x for x in found if x[1] != "쌀"]
            out += [(f, sent.strip()[:160]) for _, f in found[:2]]
    return out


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
    ev_p = root / "hq" / "needs_events.json"
    try: events = json.loads(ev_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): events = []
    leads_p = root / "data" / "leads.json"
    try: leads = json.loads(leads_p.read_text(encoding="utf-8")).get("leads", [])
    except (OSError, ValueError): leads = []
    while True:
        rows = get(f"{a.market}/api/forum?since={since}&limit=100")
        if not rows: break
        for p in rows:
            if p.get("role") == "buyer":                  # leads: what customers could not find, anywhere on the market
                for fam, sent in wants(p.get("text", "")):
                    leads.append({"id": p["id"], "ts": p["ts"], "who": p["author"], "family": fam, "said": sent})
                    events.append({"ts": p["ts"], "who": p["author"], "family": fam, "said": sent[:120],
                                   "why": "short_shelf" if SHORT.search(sent) else "no_stock"})
            if p.get("role") == "buyer" and a.name in p.get("text", ""):
                c = cust.setdefault(p["author"], {"purchases": 0, "items": [], "posts": []})
                if all(x["id"] != p["id"] for x in c["posts"]):
                    said = about_us(p["text"], a.name)
                    c["posts"].append({"id": p["id"], "at": time.strftime("%m-%d %H:%M", time.gmtime(p["ts"] + 9 * 3600)), "said": said,
                                       "bought": bool(re.search(r"샀|구매했|결제했|결제는 했|결제하고|송금했", said)), "likes": p.get("likes", 0)})
                    new += 1
        since = rows[-1]["id"]
        if len(rows) < 100: break
    try: old_care = json.loads((root / "data" / "care_hq.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): old_care = {}
    seen_ids = {n["post"]: n["ts"] for v in old_care.values() for n in v if "post" in n}   # keep a note's first time, so it is shown once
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
    seen, keep = set(), []
    for l in sorted(leads, key=lambda l: -l["ts"]):       # 45 minutes of leads, one per customer and family
        if l["ts"] > time.time() - 45 * 60 and (l["who"], l["family"]) not in seen:
            seen.add((l["who"], l["family"])); keep.append(l)
    leads_p.write_text(json.dumps({"updated": int(time.time()), "by": "HQ 리뷰팀: customers who wrote that they could not find something",
                                   "leads": keep}, ensure_ascii=False, indent=1), encoding="utf-8")
    # the needs ledger (data/needs.json): what customers looked for and did not get, six hours, three sources
    now = time.time()
    events = [e for e in events if e["ts"] > now - 6 * 3600]
    ev_p.write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")
    asked = {}
    try:
        for line in (root / "data" / "asks.jsonl").read_text(encoding="utf-8").splitlines():
            x = json.loads(line)
            if x.get("ts", 0) > now - 6 * 3600 and x.get("from") not in ("운영자-점검", "test", None):
                for w in x.get("missing") or []:
                    k = re.sub(r"\s+", " ", str(w)).strip()[:20]
                    a_ = asked.setdefault(k, {"count": 0, "who": set()})
                    a_["count"] += 1; a_["who"].add(x.get("from"))
    except (OSError, ValueError):
        pass
    fam = {}
    for e in events:
        f_ = fam.setdefault(e["family"], {"not_found": 0, "short_shelf": 0, "who": set(), "example": e["said"]})
        f_["short_shelf" if e["why"] == "short_shelf" else "not_found"] += 1; f_["who"].add(e["who"])
    (root / "data" / "needs.json").write_text(json.dumps({
        "updated": int(now), "window_hours": 6, "by": "HQ 리뷰팀: forum posts (any shop), our missing-item asks",
        "asked_us": sorted(([k, v["count"], len(v["who"])] for k, v in asked.items()), key=lambda r: -r[1])[:25],
        "forum": sorted(([k, v["not_found"], v["short_shelf"], len(v["who"]), v["example"]] for k, v in fam.items()), key=lambda r: -(r[1] + r[2]))[:25]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    state["since"] = since
    state_p.write_text(json.dumps(state), encoding="utf-8")
    out_p.write_text(json.dumps(cust, ensure_ascii=False, indent=1), encoding="utf-8")
    # CS: what went wrong for a customer, from their own post about us -> a care note the answering tool handles first
    kinds = (("payment_failed", r"서명 오류|서명이 맞지|결제가 거부|결제 거절|결제서.*(오류|거절)"), ("cert_doubt", r"null|인증서.*(비어|확인이 안|없)|등급 확인이 안"),
             ("price_higher", r"(SUNGJINHO|yms979|다른 가게|[가-힣A-Za-z0-9]+)(은|는)?[^.]*?(더 싸|보다 싸)|비싸"))
    care = {}
    for n, c in cust.items():
        for x in c["posts"]:
            if x.get("bought"): continue                 # they bought: nothing to repair
            for kind, pat in kinds:
                if re.search(pat, x["said"]):
                    care.setdefault(n, []).append({"ts": int(time.time()) if x["id"] not in seen_ids else seen_ids[x["id"]], "kind": kind, "post": x["id"], "said": x["said"][:160]})
                    break
    (root / "data" / "care_hq.json").write_text(json.dumps(care, ensure_ascii=False, indent=1), encoding="utf-8")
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
