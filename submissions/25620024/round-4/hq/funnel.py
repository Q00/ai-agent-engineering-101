#!/usr/bin/env python3
"""funnel.py: where our visitors went and why (diagnosis session, 11-29). Code only, no model, nothing bought or posted.

Five stages, one customer visit each:  방문 -> 응대 -> 결과(우리 구매 / 다른 가게 / 구매 없음) -> 이유 -> (다른 가게 -> 그 가게 이유)
Joined by the customer id ("윤예슬-867e"), which is the same in three places:
  data/visits.jsonl      what they asked us and what we answered (missing, picks)
  /api/ledger            where they paid in the hour after the visit; sealed settles carry no buyer, so the order row's
                         buyer is used; our settles are told by data/settle_state.json urls (every tunnel we ever had)
  /api/forum role=buyer  what they wrote at home (house/customer.py asks them to: which shop, what, good or bad).
                         Only the post id and reason codes are kept, never the sentence.
metrics.py lost() sees only quoted customers and what they told us; this adds the other shops and the forum.

Writes hq/funnel.jsonl (one line per run: metrics, leaks, Sankey links) and app/funnel.json (the latest, for the app).
consult.py reads the last line as its funnel block; a proposal's check metric may be any key of "metrics" (prefix f_).

  python3 funnel.py --dir <round-4> [--hours 6] [--dry]     (--dry: print, write nothing)
  python3 funnel.py --selftest
"""
import argparse, collections, json, re, time, urllib.request
from pathlib import Path

MARKET = "https://market.ourolabs.ai"
ATTRIB = 3600                     # a purchase within 1 real hour (= 1 village day) of the visit counts as its outcome
POST_WINDOW = 3 * 3600            # the home post comes after the visit and the evening
NOT_CUSTOMERS = ("test", "운영자-점검", "서명-점검", "사장님", "본사-SCM", "본사-게시", "golden", "None", "")
REASONS = [("가격", r"싸|저렴|비싸|비쌌|가격|할인"), ("등급·신선", r"등급|신선|품질|상태|싱싱"), ("기한", r"기한|유통|임박|날짜"),
           ("재고", r"없[어다었]|품절|재고"), ("응대", r"답|응답|빠르|친절|안내|결제서|틀린|엉뚱|늦|헷갈")]
STOP = {"국내산", "국산", "가정용", "무항생제", "신선한", "정식수입", "대용량", "상품"}
# leak -> where the fix lives (the consultant's lever menu; a prior, the lessons file says what worked here)
FIX = {"품목 없음": "매입: 찾는 품목 시험 매입·선매입 (needs_trials_per_window, prebuy)",
       "우리 품목 품절": "재고: 주력 품목 깊이·창마다 보충 (core_depth, buy_plan focus)",
       "견적 후 이탈": "제안: 등급 구성·가격·답장 문구 (policy.price, replyform)",
       "남이 더 쌈": "가격: 같은 등급 경쟁가 대응 (policy.price)",
       "견적 못 줌": "응대: 해석·견적 경로 (shopagent, replyform, product_dict)",
       "결제 실패": "결제: checkout 도구 (checkout)",
       "다른 품목 따로 삼": "교차판매: 묻지 않은 품목 같이 제안 (replyform, card, 진열)"}


def jl(p, n=None):
    try: rows = [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError): return []
    return rows[-n:] if n else rows


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-funnel"}), timeout=30) as r:
        return json.load(r)


def slim_post(p):
    """What is kept of a buyer post: id, time, author, whether it names us, its first reason. Never the sentence."""
    t = p.get("text") or ""
    return {"id": p["id"], "ts": p.get("ts", 0), "author": p.get("author"), "us": "아마" in t or "ZONE" in t.upper(), "why": why([t])}


def slim_row(r):
    d = r.get("data") or {}
    return {"seq": r["seq"], "kind": r["kind"], "ts": r["ts"], "data": {k: d.get(k) for k in ("order", "buyer", "shop", "name", "amount", "grade")}}


def fetch(market, t0, cache):
    """Ledger rows and buyer posts since t0. Incremental: hq/funnel_cache.json keeps the last seq / post id, so after the
    first run an hour costs about 5 calls (ledger ~300 rows/h, buyer posts ~250/h), not 50."""
    led, after = [r for r in cache.get("led", []) if r["ts"] >= t0], cache.get("seq") or -4000
    for _ in range(20):
        d = get(f"{market}/api/ledger?after={after}")
        if not d: break
        led += [slim_row(r) for r in d if r["kind"] in ("order", "settle")]; after = d[-1]["seq"]
        if len(d) < 500: break
    posts, since = [p for p in cache.get("posts", []) if p["ts"] >= t0], cache.get("post_id")
    if not since:
        head = get(f"{market}/api/forum?role=buyer&limit=1")
        since = (head[0]["id"] if head else 0) - 4000
    for _ in range(60):
        d = sorted(get(f"{market}/api/forum?role=buyer&limit=100&since={since}"), key=lambda r: r["id"])
        if not d: break
        posts += [slim_post(p) for p in d if p.get("ts", 0) >= t0]; since = d[-1]["id"]
        if len(d) < 100: break
    names = {a["card"].split("/.well-known")[0]: a["name"] for a in get(f"{market}/api/agents").get("agents", []) if a.get("card")}
    return led, posts, names, {"seq": after, "post_id": since, "led": led, "posts": posts}


def why(texts):
    """The first reason in REASONS order that the posts mention: one node per customer, not every combination."""
    t = " ".join(texts)
    return next((k for k, p in REASONS if re.search(p, t)), "기타")


def first_why(posts):
    return next((p["why"] for p in posts if p["why"] != "기타"), "기타")


def tok(s):
    return set(re.findall(r"[가-힣]{2,}", s or "")) - STOP


def asked_for(v, name):
    """True if the item bought elsewhere is something this visit asked us about (request text, picks or missing).
    A sealed purchase (name unknown) counts as asked: we cannot say it was a different item."""
    if name == "(봉인)": return True
    text = v.get("text") or ""
    mine = [str(x[0]) for x in v.get("picks") or []] + [str(x) for x in v.get("missing") or []]
    rt = tok(name)
    return any(t in text for t in rt) or any(t in m or a in t for t in rt for m in mine for a in tok(m))


def analyse(visits, led, posts, names, ours, t0, t1):
    """visits in [t0, t1), each followed for ATTRIB seconds. Pure: the selftest calls it."""
    buyer_of = {r["data"].get("order"): r["data"].get("buyer") for r in led if r["kind"] == "order"}
    settled = set()
    paid = collections.defaultdict(list)
    for r in led:
        if r["kind"] != "settle": continue
        d = r["data"]; settled.add(d.get("order"))
        b = d.get("buyer") or buyer_of.get(d.get("order"))
        if b: paid[b].append((r["ts"], d.get("shop"), d.get("name") or "(봉인)", d.get("amount"), d.get("grade")))
    ordered = collections.defaultdict(list)
    for r in led:
        if r["kind"] == "order": ordered[r["data"].get("buyer")].append((r["ts"], r["data"].get("order")))
    wrote = collections.defaultdict(list)
    for p in posts: wrote[p.get("author")].append(p)
    shop_name = lambda u: "우리" if u in ours else names.get(u, "(목록에 없는 가게)")

    links, rows = collections.Counter(), []
    for v in visits:
        if not (t0 <= v["ts"] < t1): continue
        res, miss, picks = v.get("result"), v.get("missing") or [], v.get("picks") or []
        s1 = "일부만 있음" if res == "quoted" and miss else {"quoted": "전부 견적", "missing": "없음"}.get(res, "대화만")
        later = [p for p in paid.get(v["from"], []) if v["ts"] <= p[0] <= v["ts"] + ATTRIB]
        mine = [p for p in later if p[1] in ours]; other = [p for p in later if p[1] not in ours]
        pp = [p for p in wrote.get(v["from"], []) if v["ts"] <= p["ts"] <= v["ts"] + POST_WINDOW]
        about_us = [p for p in pp if p["us"]]
        row = {"who": v["from"], "s1": s1, "posts": [p["id"] for p in pp]}
        if mine:
            row.update(s2="우리 구매", s3="구매 글: " + first_why(about_us) if about_us else "구매 글 없음")
            split = [p[2][:24] for p in other if p[2] != "(봉인)"]
            if split: row["split"] = split                           # bought here and, in the same hour, something else elsewhere
        else:
            failed = [o for o in ordered.get(v["from"], []) if v["ts"] <= o[0] <= v["ts"] + ATTRIB and o[1] not in settled]
            pk = {t for p in picks for t in tok(p[0])}
            same = [p for p in other if tok(p[2]) & pk] if pk else []
            had_it = [p for p in other if any(tok(p[2]) & tok(m) for m in miss)]
            if failed and not other: s3 = "결제 실패"
            elif other and not any(asked_for(v, p[2]) for p in other): s3 = "다른 품목 따로 삼"   # not a leak of what we were asked
            elif res == "missing" or (miss and had_it and not same):
                s3 = "우리 품목 품절" if any(tok(p[2]) & ours_items for p in other) else "품목 없음"
            elif s1 == "대화만": s3 = "견적 못 줌"
            elif same:
                q = min((p[2] for p in picks if tok(p[0]) & tok(same[0][2])), default=None)
                s3 = "남이 더 쌈" if q and (same[0][3] or 0) < q else "견적 후 이탈"
            else: s3 = "견적 후 이탈"
            row.update(s2="다른 가게" if other else "구매 없음", s3=s3)
            if other:
                op = [p for p in pp if p not in about_us]
                row.update(s4=shop_name(other[0][1]), s5="그 가게 글: " + first_why(op) if op else "그 가게 글 없음",   # distinct from s3: one name = one Sankey node
                           bought=[p[2][:24] for p in other])
        rows.append(row)
        links[(row["s1"], row["s2"])] += 1; links[(row["s2"], row["s3"])] += 1
        if row.get("s4"): links[(row["s3"], row["s4"])] += 1; links[(row["s4"], row["s5"])] += 1
    n = len(rows) or 1
    c2 = collections.Counter(r["s2"] for r in rows); c3 = collections.Counter(r["s3"] for r in rows if r["s2"] != "우리 구매")
    quoted = sum(1 for r in rows if r["s1"] in ("전부 견적", "일부만 있음"))
    m = {"f_visits": len(rows), "f_buy_rate": round(c2["우리 구매"] / n, 3), "f_rival_rate": round(c2["다른 가게"] / n, 3),
         "f_none_rate": round(c2["구매 없음"] / n, 3), "f_missing_rate": round((c3["품목 없음"] + c3["우리 품목 품절"]) / n, 3),
         "f_stockout_loss": c3["우리 품목 품절"], "f_quote_drop": round(c3["견적 후 이탈"] / quoted, 3) if quoted else None,
         "f_cheaper_loss": c3["남이 더 쌈"], "f_pay_fail": c3["결제 실패"], "f_no_quote": c3["견적 못 줌"],
         "f_other_item": c3["다른 품목 따로 삼"], "f_split_loss": sum(1 for r in rows if r.get("split")),
         "f_post_coverage": round(sum(1 for r in rows if r["posts"]) / n, 3)}
    leaks = [{"leak": k, "people": c, "share": round(c / n, 3), "to_rivals": sum(1 for r in rows if r["s3"] == k and r["s2"] == "다른 가게"),
              "fix": FIX.get(k, "")} for k, c in c3.most_common()]
    detail = {"missing_asked": collections.Counter(str(x)[:16] for v in visits if t0 <= v["ts"] < t1 for x in v.get("missing") or []).most_common(8),
              "bought_elsewhere": collections.Counter(b for r in rows for b in r.get("bought", [])).most_common(8),
              "split_items": collections.Counter(b for r in rows for b in r.get("split", [])).most_common(8),
              "rival_shops": collections.Counter(r["s4"] for r in rows if r.get("s4")).most_common(6),
              "post_ids": {k: [p for r in rows if r["s3"] == k for p in r["posts"]][:5] for k in c3}}
    return {"metrics": m, "leaks": leaks, "detail": detail, "links": [[a, b, k] for (a, b), k in links.most_common()]}


METRIC_LEAK = {"f_missing_rate": "품목 없음", "f_stockout_loss": "우리 품목 품절", "f_quote_drop": "견적 후 이탈", "f_cheaper_loss": "남이 더 쌈",
               "f_no_quote": "견적 못 줌", "f_pay_fail": "결제 실패",
               "f_other_item": "다른 품목 따로 삼", "f_split_loss": "우리도 사고 남도 삼", "f_buy_rate": "전체", "f_rival_rate": "전체", "f_none_rate": "전체"}


def lessons(root):
    """The loop's memory: every judged change whose number was a funnel metric, once, in hq/funnel_lessons.jsonl.
    Sources: consult.py proposals (id ts-i, verdict keep/revert in a later consult) and improve_log verdicts."""
    path = root / "hq" / "funnel_lessons.jsonl"
    seen = {r["id"] for r in jl(path)}
    cons = jl(root / "hq" / "consults.jsonl", 200)
    props = {f"{c['ts']}-{i}": p for c in cons for i, p in enumerate((c.get("answer") or {}).get("proposals") or [])}
    new = []
    for c in cons:
        for v in (c.get("answer") or {}).get("verdicts") or []:
            p = props.get(v.get("id")) or {}
            k = (p.get("check") or {}).get("metric", "")
            if k.startswith("f_") and v.get("verdict") in ("keep", "revert") and v["id"] not in seen:
                new.append({"id": v["id"], "at": c.get("at"), "leak": METRIC_LEAK.get(k, k), "metric": k, "change": (p.get("proposal") or "")[:160],
                            "verdict": v["verdict"], "why": (v.get("why") or "")[:160]})
    for r in jl(root / "hq" / "improve_log.jsonl", 500):
        k, rid = str(r.get("metric") or ""), f"imp-{r.get('ref')}"
        if r.get("event") == "verdict" and k.startswith("f_") and rid not in seen:
            new.append({"id": rid, "leak": METRIC_LEAK.get(k, k), "metric": k, "change": (r.get("problem") or "")[:160],
                        "verdict": r.get("verdict"), "why": f"{r.get('before')} -> {r.get('after')}"})
    if new:
        with open(path, "a", encoding="utf-8") as f: f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in new))
    return jl(path)[-12:]


ours_items = set()                # the families on our shelf, set in main(); "우리 품목 품절" = a rival sold what we normally carry


def main():
    global ours_items
    ap = argparse.ArgumentParser(); ap.add_argument("--dir"); ap.add_argument("--market", default=MARKET)
    ap.add_argument("--hours", type=float, default=6); ap.add_argument("--dry", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: return selftest()
    root, now = Path(a.dir), time.time()
    t1 = now - ATTRIB; t0 = t1 - a.hours * 3600
    st = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8"))
    ours = set(st.get("urls") or [])
    ours_items = {t for s in st.get("sales", [])[-500:] for t in tok(s.get("name"))}
    visits = [v for v in jl(root / "data" / "visits.jsonl", 3000)
              if str(v.get("from")) not in NOT_CUSTOMERS and not str(v.get("from")).startswith(("guest-", "수업-"))]   # 수업-: the class's guest door (12-01)
    cache_path = root / "hq" / "funnel_cache.json"
    try: cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError): cache = {}
    try:
        led, posts, names, cache = fetch(a.market, t0 - ATTRIB, cache)
        ours |= {u for u, n in names.items() if n == "아마-ZONE"}   # the address we have now: after a kit restart settle_state may not have it yet
    except Exception as e:                                # 429, timeout, market away: skip this hour, keep the last app/funnel.json
        return print(f"[funnel] {time.strftime('%m-%d %H:%M', time.gmtime(now + 9 * 3600))} skipped: {type(e).__name__}: {str(e)[:120]}")
    out = dict(analyse(visits, led, posts, names, ours, t0, t1), ts=int(now),
               at=time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), window_h=a.hours,
               ledger_from=round((now - led[0]["ts"]) / 3600, 1) if led else None)
    if out["ledger_from"] is not None and out["ledger_from"] < a.hours + 1:
        out["warning"] = f"ledger covers only {out['ledger_from']} h"       # the count is short, not the market
    if a.dry: return print(json.dumps(out, ensure_ascii=False, indent=1))
    out["lessons"] = lessons(root)                                       # what was tried on which leak, and how it ended
    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    with open(root / "hq" / "funnel.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(out, ensure_ascii=False) + "\n")
    (root / "app" / "funnel.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"[funnel] {out['at']} visits {out['metrics']['f_visits']} buy {out['metrics']['f_buy_rate']} rival {out['metrics']['f_rival_rate']}"
          f" top leak {out['leaks'][0]['leak'] if out['leaks'] else '-'}")


def selftest():
    global ours_items
    ours_items = {"계란"}
    O, R = "https://ours", "https://rival"
    V = [{"ts": 100, "from": "a", "result": "quoted", "picks": [["한계란 계란 20구", "B", 8000]], "missing": []},      # buys here
         {"ts": 100, "from": "b", "result": "missing", "picks": [], "missing": ["두부"]},                              # tofu at rival
         {"ts": 100, "from": "c", "result": "quoted", "picks": [["한계란 계란 20구", "B", 8000]], "missing": []},      # same egg cheaper there
         {"ts": 100, "from": "d", "result": "quoted", "picks": [["총각김치", "B", 9000]], "missing": []},              # nothing bought
         {"ts": 100, "from": "e", "result": "missing", "picks": [], "missing": ["계란"]},                              # our egg sold out, sealed rival
         {"ts": 100, "from": "f", "result": "talked", "picks": [], "missing": []},
         {"ts": 100, "from": "g", "text": "계란 있나요?", "result": "quoted", "picks": [["한계란 계란 20구", "B", 8000]], "missing": []}]
    L = [{"kind": "settle", "ts": 200, "data": {"order": "1", "buyer": "a", "shop": O, "name": "한계란 계란 20구", "amount": 8000}},
         {"kind": "settle", "ts": 300, "data": {"order": "2", "buyer": "b", "shop": R, "name": "실큰두부", "amount": 3000}},
         {"kind": "settle", "ts": 300, "data": {"order": "3", "buyer": "c", "shop": R, "name": "계란 20구 특란", "amount": 7000}},
         {"kind": "order", "ts": 250, "data": {"order": "4", "buyer": "e"}},
         {"kind": "settle", "ts": 300, "data": {"order": "4", "shop": R, "sealed": "x"}},
         {"kind": "settle", "ts": 300, "data": {"order": "6", "buyer": "g", "shop": R, "name": "배추김치 1kg", "amount": 9000}},
         {"kind": "settle", "ts": 300, "data": {"order": "7", "buyer": "a", "shop": R, "name": "실큰두부", "amount": 3000}},
         {"kind": "order", "ts": 9999, "data": {"order": "5", "buyer": "d"}}]
    P = [{"id": 1, "ts": 500, "author": "b", "text": "아마-ZONE에 두부가 없어서 다른 데서 샀어요"},
         {"id": 2, "ts": 500, "author": "c", "text": "라이벌가게 계란이 더 저렴해서 샀네요"}]
    r = analyse(V, L, [slim_post(p) for p in P], {R: "라이벌"}, {O}, 0, 1000)
    s = {x[0] + ">" + x[1]: x[2] for x in r["links"]}
    assert s["전부 견적>우리 구매"] == 1 and s["없음>다른 가게"] == 2, s
    assert s["다른 가게>남이 더 쌈"] == 1 and s["남이 더 쌈>라이벌"] == 1 and s["라이벌>그 가게 글: 가격"] == 1, s
    assert s["다른 가게>품목 없음"] == 2, s                          # tofu at a rival; e's sealed purchase (item unknown)
    assert s.get("구매 없음>견적 못 줌") == 1 and s.get("구매 없음>견적 후 이탈") == 1, s
    assert all(b.startswith("구매 글") for a, b, _ in r["links"] if a == "우리 구매"), r["links"]   # s3 of a purchase never shares a name with an s5
    assert s["다른 가게>다른 품목 따로 삼"] == 1 and r["metrics"]["f_other_item"] == 1, s     # g: asked eggs, bought kimchi
    assert r["metrics"]["f_split_loss"] == 1 and r["detail"]["split_items"] == [("실큰두부", 1)], r   # a: eggs here, tofu there
    assert r["metrics"]["f_visits"] == 7 and r["metrics"]["f_buy_rate"] == round(1 / 7, 3), r["metrics"]
    e = [x for x in r["links"] if x[0] == "없음" and x[1] == "다른 가게"]
    assert e and r["metrics"]["f_stockout_loss"] == 0, r["metrics"]     # sealed rival: item unknown, so not counted as our stockout
    print("selftest ok", json.dumps(r["metrics"], ensure_ascii=False))


if __name__ == "__main__":
    main()
