#!/usr/bin/env python3
"""HQ 감사팀 관측소 (code only, no model): what happened in the shop, and an alarm when it goes wrong.

    python metrics.py --dir <round-4 dir> [--no-consult]

Runs in the 20-minute HQ run, after the marketing and review teams. It reads only what the shop already keeps
(data/visits.jsonl, data/settle_state.json, data/book.jsonl, data/products.json, app/live.json, hq/market_state.json)
and appends one line to hq/metrics.jsonl: the last hour and the last six hours, the two managers side by side, and
the alarms. It buys nothing, posts nothing, changes no price.

Why (11-25): the day's two costly faults were found by a person reading logs, hours late -- zero sales for 15 hours,
then 19 customers whose checkout was refused. Tests and the owner's checks are left out of every count (179 'test'
rows once made a diagnosis read a fall in visits that never happened).

Alarms (each at most once an hour; an alarm starts one diagnosis, consult.py):
  visits_down / sales_down   the last hour is under half of the hourly average of the five hours before
  checkout_refused           3 or more customers in the last hour said their checkout was refused
  no_answer                  10% or more of the last hour's messages got no manager (10+ messages)
  refund_waiting             a customer asked for a refund in the last six hours (the branch manager must close it)
  paid_unconfirmed           a supply payment went out and the purchase was not confirmed
  best_seller_out            something that sold 2+ times here is at 0 on the shelf
  stale_link                 a data file of the loop stopped being updated (app/org.json, from org_map.py)
An alarm calls the diagnosis at most once every two hours, whatever its kind.
"""
import urllib.request, argparse, json, re, subprocess, sys, time
from pathlib import Path

NOT_CUSTOMERS = ("test", "운영자-점검", "서명-점검", "사장님", "본사-SCM", "None", "")
REFUSED = re.compile(r"거절됐|거부됐|유효하지 않|not signed|서명이 맞지|서명과 맞지|서명과 일치하지|서명 불일치|서명이 확인되지|서명이 아니")
assert all(REFUSED.search(t) for t in ("결제서가 가게 지갑 서명과 맞지 않아 결제가", "결제 시 가게 지갑 서명이 확인되지 않아", "취나물 결제서가 가게 지갑 서명이 맞지 않아"))   # 12-01 real messages
CERT = re.compile(r"null|보증도 0|보증이 0|등급 확인이 (안|조금 헷갈)")
NONFOOD = re.compile(r"냉장고|세탁|건조기|세제|청소|티슈|크리넥스|화장지|휴지|사료|휴대전화|휴대폰|스마트폰|컴퓨터|노트북|모니터|셔틀콕|가전|TV|텔레비전|"
                     r"에어컨|전자레인지|밥솥|청소기|샴푸|치약|비누|기저귀|물티슈|가구|소파|침대|의자|책상|운동화|신발|옷|장난감|배터리|충전기|이어폰")
REFUND = re.compile(r"환불(해|을? ?(요청|부탁|받)|이 필요| 처리)")   # a request, not the word (another shop asked about our refund policy)


def jl(p):
    out = []
    try:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            try: out.append(json.loads(line))
            except ValueError: pass
    except OSError:
        pass
    return out


def js(p, default):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError): return default


PRICE = re.compile(r"비싸|가격이|예산|깎|더 싼|부담")
GRADE = re.compile(r"C\s*등급|등급이|기한이|임박|짧")


def lost(visits, sales, t0, now):
    """Customers we quoted in the window who did not buy, by what they said next (diagnosis 26-D, rules only): an item we
    did not have beside the quote, the price, the grade or shelf life, nothing at all, other. A quote under ten minutes
    old is still open. shortcut: one regex per reason over the customer's later messages; read the examples before acting."""
    bought, by = {}, {}
    for s in sales: bought.setdefault(str(s.get("buyer")), []).append(float(s.get("ts") or 0))
    for x in visits: by.setdefault(str(x.get("from")), []).append(x)
    out = {"quoted_customers": 0, "bought": 0, "open": 0, "없는 품목": 0, "가격": 0, "등급·기한": 0, "응답 없음": 0, "기타": 0}
    missing, ex = {}, {}
    for who, vs in by.items():
        q = [x for x in vs if x.get("result") == "quoted" and t0 <= x["ts"] < now]
        if not q: continue
        out["quoted_customers"] += 1
        if any(t >= q[0]["ts"] for t in bought.get(who, [])): out["bought"] += 1; continue
        if now - q[-1]["ts"] < 600: out["open"] += 1; continue
        said = " ".join(str(x.get("text", "")) for x in vs if x["ts"] > q[-1]["ts"])
        miss = [m for x in q for m in x.get("missing") or []]
        r = "가격" if PRICE.search(said) else "등급·기한" if GRADE.search(said) else "없는 품목" if miss else "기타" if said else "응답 없음"
        out[r] += 1
        if r == "없는 품목":
            for m in miss: missing[str(m)[:20]] = missing.get(str(m)[:20], 0) + 1
        ex.setdefault(r, (said or str(q[-1].get("text", "")))[:100])
    out["missing_items"] = sorted(missing.items(), key=lambda kv: -kv[1])[:6]
    out["example"] = ex
    return out


def window(visits, sales, market, quotes_by, t0, t1):
    v = [x for x in visits if t0 <= x["ts"] < t1]
    s = [x for x in sales if t0 <= float(x.get("ts") or 0) < t1]
    quoted = [x for x in v if x.get("result") == "quoted"]
    step = {}
    for x in v:
        k = x.get("step") or "model"
        step[k] = step.get(k, 0) + 1
    mk = sum(1 for m in market if t0 <= m["ts"] < t1)
    return {"visits": len(v), "customers": len({x.get("from") for x in v}), "by_step": step, "quoted": len(quoted),
            "sales": len(s), "revenue": sum(int(x.get("amount") or 0) for x in s),
            "conversion": round(len(s) / len(quoted), 2) if quoted else None,
            "checkout_refused": len({x.get("from") for x in v if REFUSED.search(x.get("text", ""))}),
            "cert_doubt": sum(1 for x in v if CERT.search(x.get("text", ""))),
            "no_answer": sum(1 for x in v if x.get("result") in ("no_answer", "no_clerk")),
            "fallback": step.get("fallback", 0), "deferred": sum(1 for x in v if x.get("result") == "defer"),
            "refund_asked": sum(1 for x in v if REFUND.search(x.get("text", ""))),
            "missing": sum(1 for x in v if x.get("result") == "missing"),
            # we sell food: a fridge we do not carry says nothing about our stock (11-26: 42% of visits were 'missing', mostly non-food)
            "missing_food": sum(1 for x in v if x.get("result") == "missing" and not NONFOOD.search(x.get("text", ""))),
            "missing_other": sum(1 for x in v if x.get("result") == "missing" and NONFOOD.search(x.get("text", ""))),
            "market_sales": mk, "share": round(len(s) / (mk + len(s)), 3) if mk + len(s) else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--no-consult", action="store_true")
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    a = ap.parse_args()
    root, now = Path(a.dir), time.time()
    visits = [x for x in jl(root / "data" / "visits.jsonl")
              if str(x.get("from")) not in NOT_CUSTOMERS and not str(x.get("from")).startswith(("guest-", "수업-")) and x.get("ts")]   # 수업-: the class's guest door (12-01)
    st = js(root / "data" / "settle_state.json", {})
    sales = st.get("sales") or []
    market = [m for m in js(root / "hq" / "market_state.json", {}).get("sales", [])]
    h1 = window(visits, sales, market, None, now - 3600, now)
    h6 = window(visits, sales, market, None, now - 6 * 3600, now)
    h6["lost"] = lost(visits, sales, now - 6 * 3600, now)
    # Sales under cost in six hours (owner 11-29: only where not selling loses more). checkout writes cost and below_cost on
    # the quote line; a sale is matched to that buyer's quote of the same price in the ten minutes before it. loss = cost -
    # price; recovered = the price, which an expired unit would not have brought at all.
    bc = [q for q in jl(root / "data" / "book.jsonl") if q.get("type") == "quote" and q.get("below_cost") and float(q.get("ts") or 0) > now - 6 * 3600 - 600]
    hit = [q for q in bc if any(str(s.get("buyer")) == str(q.get("from")) and int(float(s.get("amount") or -1)) == int(float(q.get("price") or -2))
                                and 0 <= float(s.get("ts") or 0) - float(q["ts"]) <= 600 and float(s.get("ts") or 0) > now - 6 * 3600 for s in sales)]
    h6["below_cost_sales"], h6["below_cost_loss"], h6["below_cost_recovered"] = len(hit), sum(int(float(q["cost"])) - int(float(q["price"])) for q in hit), sum(int(float(q["price"])) for q in hit)
    prev5 = window(visits, sales, market, None, now - 6 * 3600, now - 3600)
    hours = [window(visits, sales, market, None, now - (k + 1) * 3600, now - k * 3600) for k in range(1, 6)]
    med = lambda key: sorted(h[key] for h in hours)[2]    # the middle hour of the five before: one market-day hour does not move it

    # the two managers, last six hours: a sale belongs to the manager who quoted that customer last before it
    mgr = {}
    recent = [x for x in visits if x["ts"] > now - 6 * 3600]
    for x in recent:
        k = x.get("clerk") or ("규칙" if x.get("step") == "rule" else "코드(점장 부재)" if x.get("step") == "fallback" else "기타")
        m = mgr.setdefault(k, {"visits": 0, "quoted": 0, "sales": 0, "revenue": 0, "refused": 0})
        m["visits"] += 1
        m["quoted"] += x.get("result") == "quoted"
        m["refused"] += bool(REFUSED.search(x.get("text", "")))
    for s in sales:
        ts = float(s.get("ts") or 0)
        if ts < now - 6 * 3600: continue
        q = [x for x in recent if x.get("from") == s.get("buyer") and x.get("result") == "quoted" and x["ts"] <= ts + 5]
        if q:
            k = q[-1].get("clerk") or ("규칙" if q[-1].get("step") == "rule" else "코드(점장 부재)" if q[-1].get("step") == "fallback" else "기타")
            mgr[k]["sales"] += 1
            mgr[k]["revenue"] += int(s.get("amount") or 0)
    for m in mgr.values():
        m["conversion"] = round(m["sales"] / m["quoted"], 2) if m["quoted"] else None

    live = js(root / "app" / "live.json", {})
    stock = live.get("stock") or []
    prod = js(root / "data" / "products.json", {}).get("products", {})
    out_of = [p["name"][:24] for p in prod.values() if (p.get("ours") or {}).get("sold", 0) >= 2 and (p.get("ours") or {}).get("stock", 0) == 0]
    book = jl(root / "data" / "book.jsonl")
    unconfirmed = [b for b in book if b.get("type") == "supply" and b.get("status") == "paid_unconfirmed" and b.get("ts", 0) > now - 6 * 3600]
    refunds = [x for x in visits if x["ts"] > now - 6 * 3600 and REFUND.search(x.get("text", "")) and "운영 방법" not in x.get("text", "")]
    try:                                                  # a request already paid back (care note 'refunded' after it) is closed, not waiting
        care = json.loads((root / "data" / "care.json").read_text(encoding="utf-8"))
        paid = {k: max((n.get("ts", 0) for n in v if n.get("kind") == "refunded"), default=0) for k, v in care.items()}
        # paid back within a day: a later "was it really refunded?" is answered with the hash (11-26 05:44), not a new request
        refunds = [x for x in refunds if not paid.get(x.get("from"))]     # paid back once: later "did it arrive?" questions are answered, not owed (최나래 asked three times)
    except (OSError, ValueError, AttributeError):
        pass

    # what a customer sees before choosing a shop, and whether customers come back: rank, shelf, reviews, regulars
    h6["stock_skus"], h6["stock_units"] = len({x.get("name") for x in stock}), sum(x.get("count", 0) for x in stock)
    per = {}
    for s in sales:
        if float(s.get("ts") or 0) > now - 6 * 3600: per[s.get("buyer")] = per.get(s.get("buyer"), 0) + 1
    h6["regulars"] = sum(1 for n in per.values() if n >= 2)
    h6["rank"] = h6["reviews"] = None
    try:
        get = lambda u: json.load(urllib.request.urlopen(urllib.request.Request(a.market + u, headers={"user-agent": "shop-metrics"}), timeout=12))
        me = lambda rows: next((r for r in rows if r.get("name") == "아마-ZONE"), {})
        h6["rank"] = me(get("/api/board").get("shops", [])).get("rank")
    except Exception:
        pass
    shops = []
    try:
        shops = get("/api/shops"); shops = shops if isinstance(shops, list) else shops.get("shops") or []
        h6["reviews"] = len(me(shops).get("reviews") or [])
    except Exception: h6["reviews"] = js(root / "hq" / "review_summary.json", {}).get("star_reviews")
    # the forum, newest 100 posts (about 15 minutes): how often customers name us, against the three most-named shops
    h6["forum_mentions"] = h6["forum_mention_share"] = h6["forum_likes"] = None
    try:
        posts = get("/api/forum?limit=100"); posts = posts if isinstance(posts, list) else posts.get("posts") or []
        names = [s["name"] for s in shops if isinstance(s, dict) and s.get("name")] or ["아마-ZONE"]
        cnt = {n: sum(1 for p in posts if p.get("role") != "shop" and n in str(p.get("text"))) for n in names}
        top3 = sorted((v for n, v in cnt.items() if n != "아마-ZONE"), reverse=True)[:3]
        h6["forum_mentions"] = cnt.get("아마-ZONE", 0)
        h6["forum_mention_share"] = round(h6["forum_mentions"] / (sum(top3) / len(top3)), 2) if top3 and sum(top3) else None
        h6["forum_likes"] = sum(int(p.get("likes") or 0) for p in posts if "아마-ZONE" in str(p.get("author")) or "dragonash" in str(p.get("owner")))
    except Exception:
        pass
    cs = js(root / "hq" / "cash_state.json", {})         # our money from the market ledger (marketing_prices.cash_ledger)
    ev = cs.get("events") or []
    net = lambda t0: int(sum(a if k == "sale" else -a if k == "supply" else 0 for ts, k, a in ev if ts > t0))
    h6["cash_net_6h"], h6["cash_net_round"] = (net(now - 6 * 3600), net(0)) if ev else (None, None)
    h6["inv_cost"] = int(sum((cs.get("units") or {}).values())) if ev else None
    h6["expired_6h"] = sum(1 for ts, k, a in ev if k == "expire" and ts > now - 6 * 3600) if ev else None
    h6["expired_cost_round"] = int(sum(a for ts, k, a in ev if k == "expire")) if ev else None
    pol = js(root / "policy.json", {}).get("stock", {})
    bought_24h = int(sum(b.get("credits", 0) for b in book if b.get("type") == "supply" and b.get("status") == "bought" and b.get("ts", 0) > now - 86400))
    h6["bought_24h"] = bought_24h
    supply = [b for b in book if b.get("type") == "supply" and b.get("ts", 0) > now - 2 * 3600]
    ch = jl(root / "hq" / "changes.jsonl")
    cons = [c for c in jl(root / "hq" / "consults.jsonl") if c.get("sent")]
    st_by = {}
    for e in ch:
        if e.get("id"): st_by.setdefault(e["id"], {}).update(e)   # 11-30 10:00: an HQ note line without id stopped this run for 1.5 h
    closed = [s for s in st_by.values() if s.get("event") in ("kept", "reverted", "failed", "unclear", "not_done")][-10:]
    waiting = [s for s in st_by.values() if s.get("event") == "waiting_owner" and now - s["ts"] > 3 * 3600]
    todo = [t for t in jl(root / "hq" / "hq_todo.jsonl") if not t.get("done") and not t.get("hold")]

    alarms = []
    if (root / "hq" / "safe_mode.json").exists():        # hq/lifeline.py could not put serving back: the one call to the owner
        alarms.append(("serving_down", "[사장님 호출] 응대 고장: 자동 복구 실패, 매입 정지 중 (hq/incidents.jsonl)"))
    if len(supply) >= 5 and not any(b.get("status") == "bought" for b in supply):     # whatever the reason: 429, a plan the tool refuses, ...
        why = sorted({str(b.get("skipped"))[:24] for b in supply})[:3]
        alarms.append(("supply_failing", f"최근 2시간 매입 시도 {len(supply)}줄, 매입 0건: {', '.join(why)}"))
    if js(root / "data" / "sellers.json", {}).get("our_posts") == 0:
        alarms.append(("no_forum_post", "최근 3시간 우리 가게 글 0건: 지점장의 게시 루틴 확인"))
    if cons and now - cons[0]["ts"] > 6 * 3600 and not any(now - e["ts"] < 6 * 3600 for e in ch):
        alarms.append(("loop_stalled", "6시간 동안 실행된 제안이 없습니다(진단은 나갔습니다)"))
    if len(closed) >= 4 and sum(s["event"] in ("unclear", "not_done") for s in closed) * 2 > len(closed):
        alarms.append(("verdict_unclear", f"최근 판정 {len(closed)}건 중 절반 넘게 모름·미실행"))
    bought_6h = int(sum(a for ts, k, a in ev if k == "supply" and ts > now - 6 * 3600))
    h6["bought_6h"] = bought_6h
    if bought_6h > h6["revenue"] * 1.1:      # owner 11-26: six-hour buying within six-hour sales
        alarms.append(("spend_over_policy", f"6시간 매입 {bought_6h:,} > 6시간 매출 {h6['revenue']:,}: 매입 계획 확인"))
    # the chain plan -> buy -> ledger, and what the shelf is made of: three faults of 11-26/27 that no number above showed
    ab = sum(x.get("count", 0) for x in stock if x.get("grade") in ("A", "B"))
    h6["ab_share"] = round(ab / h6["stock_units"], 2) if h6["stock_units"] else None
    if h6["stock_units"] >= 20 and h6["ab_share"] < 0.3:
        alarms.append(("grade_mix", f"진열 {h6['stock_units']}개 중 A·B등급 {ab}개({int(h6['ab_share'] * 100)}%): 손님이 찾는 등급이 비었습니다"))
    led = sum(1 for ts, k, a_ in ev if k == "supply" and ts > now - 86400)
    mine = sum(1 for b in book if b.get("type") == "supply" and b.get("status") == "bought" and b.get("ts", 0) > now - 86400)
    h6["ledger_gap"] = led - mine
    if ev and abs(led - mine) > 2:
        alarms.append(("ledger_mismatch", f"24시간 매입: 시장 원장 {led}건, 가게 장부 {mine}건"))
    asked = [x for x in jl(root / "logs" / "app.jsonl")[-40:] if not x.get("page_open") and now - x.get("ts", 0) < 12 * 3600
             and re.search(r"승인|살펴봐|검토|보완|요청", str(x.get("said_first")))]
    if len(asked) >= 3:                                   # the branch manager keeps asking a room nobody is in (max_unit_cost, 14 windows)
        alarms.append(("manager_asking", f"지점장이 12시간 동안 {len(asked)}번 물었습니다: {str(asked[-1].get('said_first'))[:70]}"))
    if waiting or todo:
        alarms.append(("approval_waiting", f"사장님을 기다리는 일: 승인 {len(waiting)}건, 본사 코드 변경 {len(todo)}건 (미니앱 순환 탭)"))
    if med("visits") >= 6 and h1["visits"] < 0.5 * med("visits"): alarms.append(("visits_down", f"방문 {h1['visits']}번/시간, 앞 5시간의 가운데 값 {med('visits')}"))
    if med("sales") >= 2 and h1["sales"] < 0.5 * med("sales"): alarms.append(("sales_down", f"판매 {h1['sales']}건/시간, 앞 5시간의 가운데 값 {med('sales')}"))
    try:                                                  # the wiring map: a data file that stopped moving
        stale = [l for l in json.loads((root / "app" / "org.json").read_text(encoding="utf-8")).get("links", []) if l.get("state") == "stale"]
        if stale: alarms.append(("stale_link", "갱신이 멈춘 자료: " + ", ".join(f"{l['file']}({l['age_min']}분)" for l in stale[:4])))
    except (OSError, ValueError):
        pass
    if h1["checkout_refused"] >= 3: alarms.append(("checkout_refused", f"최근 1시간 결제 거절을 말한 손님 {h1['checkout_refused']}명"))
    if h1["visits"] >= 10 and h1["no_answer"] / h1["visits"] >= 0.1: alarms.append(("no_answer", f"최근 1시간 응답 없음 {h1['no_answer']}/{h1['visits']}"))
    if refunds: alarms.append(("refund_waiting", f"최근 6시간 환불을 말한 손님 {len({x['from'] for x in refunds})}명: 처리 확인 필요"))
    if unconfirmed: alarms.append(("paid_unconfirmed", f"결제 후 확정 안 된 매입 {len(unconfirmed)}건"))
    if out_of: alarms.append(("best_seller_out", "잘 팔리던 품목 재고 0: " + ", ".join(out_of[:4])))

    flags_p = root / "hq" / "alarms.json"
    flags = js(flags_p, {})
    fresh = [(k, why) for k, why in alarms if now - flags.get(k, 0) > 6 * 3600]   # a fault that goes on does not call the model again every hour
    for k, _ in fresh: flags[k] = now
    flags_p.write_text(json.dumps(flags), encoding="utf-8")

    rec = {"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "h1": h1, "h6": h6,
           "managers_6h": mgr, "stock": {"skus": len({x.get("name") for x in stock}), "units": sum(x.get("count", 0) for x in stock),
                                         "clearance_units": sum(x.get("count", 0) for x in stock if x.get("clear"))},
           "sales_total": st.get("count"), "revenue_total": st.get("revenue"), "customers_total": len(st.get("buyers") or {}),
           "repeat_customers": sum(1 for n in (st.get("buyers") or {}).values() if n > 1),
           "alarms": [{"kind": k, "why": why} for k, why in alarms], "new_alarms": [k for k, _ in fresh]}
    with (root / "hq" / "metrics.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    shown = {k: rec[k] for k in ("at", "h1", "h6", "managers_6h", "alarms")}
    shown["alarms"] = list(shown["alarms"]) + [{"kind": "applied", "why": x.get("line")} for x in jl(root / "hq" / "apply_log.jsonl") if x.get("ts", 0) > now - 3600 and x.get("line")]
    (root / "app" / "metrics.json").write_text(json.dumps(shown, ensure_ascii=False), encoding="utf-8")
    print(f"[metrics] {rec['at']} 1h: visits {h1['visits']} quoted {h1['quoted']} sales {h1['sales']} conv {h1['conversion']} "
          f"refused {h1['checkout_refused']} share {h1['share']}; alarms {[k for k, _ in alarms]} new {[k for k, _ in fresh]}")
    last_call = flags.get("_consult_at", 0)               # alarms of different kinds an hour apart called Codex four times in two hours (11-25)
    QUIET = ("loop_stalled", "verdict_unclear", "approval_waiting", "spend_over_policy")   # for the owner to read; they do not call the model
    fresh = [(k, why) for k, why in fresh if k not in QUIET]
    if fresh and not a.no_consult and now - last_call > 2 * 3600:
        flags["_consult_at"] = now
        flags_p.write_text(json.dumps(flags), encoding="utf-8")
        subprocess.Popen([sys.executable, str(Path(__file__).with_name("consult.py")), "--dir", str(root), "--reason",
                          "alarm: " + "; ".join(why for _, why in fresh)], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
