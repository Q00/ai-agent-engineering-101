#!/usr/bin/env python3
"""improve_brief.py: the problem board of the self-improvement loop (owner 11-29). Code only, no model.

Every hour the loop (this session's hourly check) runs this, takes the worst problem that is not already being worked on,
fixes it (a rule, HQ code, or a new tool through cand_ -> golden -> apply), and writes what it changed to hq/improve_log.jsonl
with the number that should move. An hour later this board measures that number again and says kept / no effect / worse.

  python3 improve_brief.py --dir <round-4>            print the board (JSON)
  python3 improve_brief.py --dir <round-4> --log '{"problem": "...", "change": "...", "metric": "<key>", "commit": "..."}'
"""
import argparse, collections, json, re, statistics, time, urllib.request
from pathlib import Path

FOCUS = {"Gab7c8b3d": "계란", "G02f9f99c": "김치", "G159be1f8": "취나물", "G0467ce40": "쌀"}


def jl(p, n=None):
    # 12-07: one bad line (two rows joined by a literal \\n, cand_forumpost) emptied the whole book: bought 0 for 3 hours
    try: lines = Path(p).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError: return []
    rows = []
    for l in lines:
        try: rows.append(json.loads(l)) if l.strip() else None
        except ValueError: pass
    return rows[-n:] if n else rows


def measure(root, t0, t1):
    """The numbers the loop can move, over [t0, t1)."""
    b = [r for r in jl(root / "data" / "book.jsonl", 3000) if t0 <= float(r.get("ts") or 0) < t1]
    sup = [r for r in b if r.get("type") == "supply"]
    sales = [s for s in json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("sales", []) if t0 <= float(s.get("ts") or 0) < t1]
    vis = [v for v in jl(root / "data" / "visits.jsonl", 2000) if t0 <= v.get("ts", 0) < t1 and v.get("from") not in ("운영자-점검", "test", "golden", "본사-게시") and not str(v.get("from")).startswith("수업-")]
    sh = [r for r in jl(root / "hq" / "dict_shadow.jsonl", 2000) if t0 <= r.get("ts", 0) < t1]
    fw_all = jl(root / "hq" / "forum_watch.jsonl", 500)
    recl = {r.get("post") for r in fw_all if r.get("kind") == "reclass"}   # 12-04: a later checked row moves a post out of complaints
    fw = [r for r in fw_all if t0 <= r.get("ts", 0) < t1 and not (r.get("kind") == "complaint" and r.get("post") in recl)]
    inc = [r for r in jl(root / "hq" / "incidents.jsonl", 300) if t0 <= r.get("ts", 0) < t1 and r.get("kind") not in ("bundle_changed", "lkg_official", "lkg_first")]
    pt = [r for r in jl(root / "hq" / "post_timer.log", 300) if t0 <= r.get("ts", 0) < t1]
    m = {"sales": len(sales), "revenue": sum(int(s.get("amount") or 0) for s in sales), "visits": len(vis),
         "quoted": sum(1 for v in vis if v.get("result") == "quoted"), "missing_visits": sum(1 for v in vis if v.get("result") == "missing"),
         "bought": sum(1 for r in sup if r.get("status") == "bought"), "spent": int(sum(float(r.get("credits") or 0) for r in sup if r.get("status") == "bought")),
         "wrong_product": sum(1 for r in sh if r.get("dict") == "no"), "dict_differs": sum(1 for r in sh if r.get("differs")),
         "complaints": sum(1 for r in fw if r.get("kind") == "complaint"), "cheaper_rivals": sum(1 for r in fw if r.get("kind") == "cheaper"),
         "incidents": len(inc), "posts": sum(1 for r in pt if r.get("result") == "posted"), "post_429": sum(1 for r in pt if "429" in str(r.get("result")))}
    m["quote_rate"] = round(m["quoted"] / m["visits"], 2) if m["visits"] else None
    for sku, nm in FOCUS.items():
        q = [r for r in sup if r.get("sku") == sku]
        m[f"refused_{nm}"] = sum(1 for r in q if r.get("skipped")); m[f"bought_{nm}"] = sum(1 for r in q if r.get("status") == "bought")
        m[f"sold_{nm}"] = sum(1 for s in sales if nm in str(s.get("name")))
    fun = jl(root / "hq" / "funnel.jsonl", 1)            # hq/funnel.py: the latest count of where visitors went (its own window)
    if fun and not fun[0].get("warning"): m.update({k: v for k, v in (fun[0].get("metrics") or {}).items() if k.startswith("f_")})
    m["refused_by_reason"] = dict(collections.Counter(str(r.get("skipped")) for r in sup if r.get("skipped") and r.get("skipped") != "견적 429"))   # 12-09: a 429 is logged before its retry (374/374 retried, 0 lost); "견적 실패 429" is the loss
    # 12-14 (diagnosis): distinct customers, not asks; one customer asking three times read as 설탕 3, 꿀 3 and a buy order
    m["missing_top"] = collections.Counter(k for _, k in {(str(v.get("from")), str(x)[:16]) for v in vis for x in v.get("missing") or []}).most_common(5)
    return m


def top_unplanned(skus, plan, top=10, shallow=()):
    """The market's best sellers over six hours (product dictionary sold_6h) that have no line in our buy plan: name, count, the
    plan's own reason. A SKU on no_buy is the owner's choice and is left out (it says so in skipped anyway). 12-01 10:35 (tiers):
    so are SKUs outside the focus list and the C tier (shallow), where an empty shelf is the strategy; the board's
    top10_no_sale line still names the market's best sellers we sold none of."""
    lines = {i.get("sku") for i in plan.get("items") or []}
    best = sorted(((int(v.get("sold_6h") or 0), k) for k, v in skus.items() if v.get("kind") == "food"), reverse=True)[:top]
    sk = plan.get("skipped") or {}
    return [{"sku": k, "name": str(skus[k].get("name") or k)[:14], "sold_6h": n, "why": str(sk.get(k) or "계획에 없음")[:60]}
            for n, k in best if n and k not in lines and "no_buy" not in str(sk.get(k)) and "not a focus SKU" not in str(sk.get(k)) and k not in shallow
            and not any(w in str(sk.get(k)) for w in ("covers the target", "judgment:", "시험 총액", "단 없음 줄을 먼저 끊음", "수율 낮음", "견적 낭비", "목표 채움"))]   # 18:33: the plan's own choice (shelf covers it, not selling, trial done), not a gap; 12-06 18:4x: also quotes over the owner's cap (시금치 4 h on top)


assert top_unplanned({"G1": {"kind": "food", "sold_6h": 106, "name": "새청무 쌀 5kg"}, "G2": {"kind": "food", "sold_6h": 50, "name": "계란"}},
                     {"items": [{"sku": "G2"}], "skipped": {"G1": "boost off: past its hours"}}) == [
    {"sku": "G1", "name": "새청무 쌀 5kg", "sold_6h": 106, "why": "boost off: past its hours"}]
assert top_unplanned({"G3": {"kind": "food", "sold_6h": 21, "name": "부추"}, "G4": {"kind": "food", "sold_6h": 25, "name": "고등어"}},
                     {"items": [], "skipped": {"G3": "부추: not a focus SKU: the shelf is sold", "G4": "focus: over this window's limit"}}, shallow={"G4"}) == []
assert top_unplanned({"G5": {"kind": "food", "sold_6h": 24, "name": "김치"}, "G6": {"kind": "food", "sold_6h": 30, "name": "계란"}},
                     {"items": [], "skipped": {"G5": "focus: 2 A/B on the shelf covers the target 2", "G6": "focus: over this window's limit (1 + 2 x 2 > 3)"}})[0]["sku"] == "G6"


assert top_unplanned({"G8": {"kind": "food", "sold_6h": 13, "name": "쌀2kg"}}, {"items": [], "skipped": {"G8": "목표 채움: 진열 3/3"}}) == []
assert top_unplanned({"G7": {"kind": "food", "sold_6h": 18, "name": "시금치"}}, {"items": [], "skipped": {"G7": "6시간 수율 낮음: 상한 초과·C만, 견적을 잘 사는 품목에 넘김"}}) == []


# 13주차 2) (owner '6개 모두 수행'): goods customers asked for that the catalog lacked. A new catalog entry of the product itself
# goes on the board; holders, cases and cleaners for it do not (12-01: no look-alike product). Board only: a trial (exact spec,
# 2-3 units, about 10,000) is a decision for the loop, and not while stock at cost is over 100,000 (no new buy lines then).
WATCH = {"세탁세제": re.compile(r"세탁\s*세제|(액체|가루|캡슐|드럼|일반)\s*세제"), "치약": re.compile(r"치약"), "칫솔": re.compile(r"칫솔")}
WATCH_NOT = re.compile(r"꽂이|거치대|걸이|케이스|살균기|홀더|교정|세척\s*전용|디스펜서|짜개|주방\s*세제|식기")


def watch_hits(names):
    return [(k, n) for n in names for k, rx in WATCH.items() if rx.search(n) and not WATCH_NOT.search(n)]


assert watch_hits(["티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기"]) == []
assert watch_hits(["페리오 토탈7 치약 120g x 3개", "퍼실 드럼용 액체세제 2.7L", "참그린 주방세제 1L"]) == [("치약", "페리오 토탈7 치약 120g x 3개"), ("세탁세제", "퍼실 드럼용 액체세제 2.7L")]


def catalog_watch(root, now):
    """New WATCH entries since the last board, with when each was first seen (hq/catalog_watch.json)."""
    p = root / "hq" / "catalog_watch.json"
    try: seen = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): seen = {}
    try: c = json.loads((root / "data" / "catalog_names.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return [], seen
    names = [x.strip() for k in ("food", "goods") for x in str(c.get(k) or "").split(" | ") if x.strip()]
    hits = watch_hits(names)
    for k, n in hits: seen.setdefault(n, {"kind": k, "first": int(now)})
    try: p.write_text(json.dumps(seen, ensure_ascii=False), encoding="utf-8")
    except OSError: pass
    return [(k, n, seen[n]["first"]) for k, n in hits], seen


def board(root, now=None):
    root, now = Path(root), now or time.time()
    cur, prev = measure(root, now - 3600, now), measure(root, now - 7200, now - 3600)
    try: stock = json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", [])
    except (OSError, ValueError): stock = []
    empty = [nm for nm in FOCUS.values() if not any(nm in str(x.get("name")) and x.get("grade") in ("A", "B") for x in stock)]
    problems = []                                          # (weight, key, text): money and customers first
    # 11-30 (diagnosis instruction 5): why each focus SKU could not be stocked over six hours, from the supply rows of the book:
    # over_cap (the quote was dearer than the cap), poor_quote (C or a B at its edge), quote_limit (429). The top three lead the report.
    bn = collections.defaultdict(collections.Counter)
    for r in jl(root / "data" / "book.jsonl", 3000):
        if r.get("type") != "supply" or float(r.get("ts") or 0) < now - 6 * 3600: continue
        w = str(r.get("skipped") or r.get("status") or "")
        bn[str(r.get("sku"))]["bought" if w == "bought" else "over_cap" if "상한" in w else "poor_quote" if ("C 견적" in w or "경계" in w) else "quote_limit" if "429" in w else "other"] += 1
    try: names = {i["sku"]: (i.get("name") or "")[:10] for i in json.loads((root / "data" / "buy_plan.json").read_text(encoding="utf-8")).get("items", [])}
    except (OSError, ValueError): names = {}
    miss = sorted(((sum(v for k, v in c.items() if k != "bought"), sku, c) for sku, c in bn.items()), reverse=True)[:3]
    cur["bottleneck"] = [{"sku": sku, "name": names.get(sku, sku), **c} for n, sku, c in miss if n]
    if cur["bottleneck"]:
        problems.append((72, "bottleneck", "병목 상위(6시간): " + "; ".join(f'{b["name"]} 산 것 {b.get("bought", 0)}, ' + ", ".join(f"{k} {v}" for k, v in b.items() if k not in ("sku", "name", "bought")) for b in cur["bottleneck"])))
    # 11-30 09:40 (diagnosis): 새청무 5kg, the market's best seller, had no plan line for 7 hours (its boost ran out, base 0) and
    # the bottleneck count never saw it: it only counts wholesale attempts. The market's top ten with no line of ours, and why.
    try:
        plan = json.loads((root / "data" / "buy_plan.json").read_text(encoding="utf-8"))
        pd_ = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8")).get("skus") or {}
        pol0 = json.loads((root / "policy.json").read_text(encoding="utf-8")).get("stock") or {}
        cur["top_unplanned"] = top_unplanned(pd_, plan, shallow=set((((pol0.get("tiers") or {}).get("C")) or {}).get("skus", [])))
        if cur["top_unplanned"]:
            problems.append((96, "top_unplanned", "시장 상위인데 계획 줄 0: " + "; ".join(f'{x["name"]}(시장 6시간 {x["sold_6h"]}건): {x["why"]}' for x in cur["top_unplanned"][:3])))
        pol = json.loads((root / "policy.json").read_text(encoding="utf-8")).get("stock") or {}
        # 12-01 10:20 (tiers, diagnosis): the report's first lines. An A-tier SKU (720 h, never empty) with no A/B unit is an
        # alarm on the board (95, not an owner call); the market's top ten we sold none of in six hours.
        jd, sk = plan.get("judgment") or {}, plan.get("skipped") or {}
        lines = {i.get("sku") for i in plan.get("items") or []}
        a0 = [k for k in ((pol.get("tiers") or {}).get("A") or {}).get("skus", []) if int((jd.get(k) or {}).get("ab_on_shelf", 1)) <= 0]
        cur["tier_a_empty"] = [f'{str((pd_.get(k) or {}).get("name") or k)[:10]}({"매입 줄 있음" if k in lines else str(sk.get(k) or "계획에 없음")[:40]})' for k in a0]
        if a0: problems.append((95, "tier_a_empty", "A단 A·B 0: " + "; ".join(cur["tier_a_empty"])))
        try: sold = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])
        except (OSError, ValueError): sold = []
        ours6 = collections.Counter(x[1] for x in sold if x[0] > now - 6 * 3600)
        best = sorted(((int(v.get("sold_6h") or 0), k) for k, v in pd_.items() if v.get("kind") == "food"), reverse=True)[:10]
        cur["top10_no_sale"] = [f'{str(pd_[k].get("name") or k)[:10]}(시장 {n})' for n, k in best if n and not ours6.get(k)]
        for lever in ("boost", "expansion"):
            lv = pol.get(lever) or {}
            end = float(lv.get("since") or 0) + float(lv.get("hours") or 0) * 3600
            if lv and not lv.get("verdict") and end - 1800 <= now <= end + 24 * 3600:   # a recorded verdict ends the warning
                problems.append((95, f"lever_{lever}", f'시간 레버 {lever}: {time.strftime("%H:%M", time.gmtime(end + 9 * 3600))} 만료{"됨" if now > end else " 예정"}, 판정 필요(만료가 판정을 대신하지 않게)'))
    except (OSError, ValueError):
        pass
    try:                                                   # 11-30: a buy hold leads the board (and so the hourly report)
        h = json.loads((root / "hq" / "buy_hold.json").read_text(encoding="utf-8"))
        problems.append((110, "buy_hold", f'매입 멈춤: {h.get("why")}, {int((now - float(h.get("ts") or now)) / 60)}분째'))
    except (OSError, ValueError):
        pass
    if cur["incidents"]: problems.append((100, "incidents", f'사건 {cur["incidents"]}건'))
    hits, _ = catalog_watch(root, now)
    cur["catalog_watch"] = [f"{k}: {n[:40]}" for k, n, _ in hits]
    if hits: problems.append((85, "catalog_watch", "손님이 찾던 생활용품 카탈로그 등장: " + "; ".join(f'{k} {n[:30]}({time.strftime("%m-%d %H:%M", time.gmtime(t + 9 * 3600))}부터)' for k, n, t in hits[:3])
                              + " · 시험 매입은 정확한 규격만 2~3개 약 10,000, 재고 원가 100k 아래일 때"))
    # 12-01 (diagnosis): a tool proposal the manager did not forge in 2 hours (hq/apply.py to_hq) is this loop's to make as cand_
    st = {}
    for e in jl(root / "hq" / "changes.jsonl"):
        if e.get("id"): st.setdefault(e["id"], {}).update(e)
    tq = [x for x in st.values() if x.get("event") == "to_hq"]
    if tq: problems.append((88, "tool_proposal", f"도구 제안 {len(tq)}건(지점장 2시간 미실행, cand_로 처리): " + "; ".join(f'#{x.get("id")} {x.get("tool")}: {str(x.get("what"))[:90]}' for x in tq[:3]) + " (반영 때 promote --what에 #id를 넣어야 닫힘)"))
    if cur["complaints"]: problems.append((90, "complaints", f'우리 가게 불만 글 {cur["complaints"]}건'))
    # 11-29 15:40 (diagnosis): the market's sales rose 101 -> 131 an hour while our visits fell 35 -> 27 -> 21; a customer picks a
    # shop by its name, its stock count and two reviews, and our shelf was 34 units against hundreds at the top shops.
    try:
        with urllib.request.urlopen(urllib.request.Request("https://market.ourolabs.ai/api/shops", headers={"user-agent": "amazone-hq-improve"}), timeout=20) as r:
            d = json.load(r)
        shops = sorted(((sum((x.get("stock") or {}).values()), len(x.get("stock") or {}), x.get("name")) for x in (d.get("shops", d) if isinstance(d, dict) else d)), reverse=True)
        us = next((x for x in shops if x[2] == "아마-ZONE"), None)
        if us:
            top = int(statistics.median(x[0] for x in shops[:10]))
            cur.update(stock_units=us[0], stock_kinds=us[1], stock_rank=1 + shops.index(us), stock_top10_median=top, shops=len(shops))
            if us[0] < 0.5 * top and cur["visits"] < 0.8 * prev["visits"]:
                problems.append((75, "visits", f'방문 {prev["visits"]} → {cur["visits"]}, 진열 {us[0]}개 {us[1]}종으로 {len(shops)}곳 중 {1 + shops.index(us)}위 (상위 10곳 중앙 {top}개)'))
    except Exception:
        pass                                               # market away: the board goes on without this line
    if cur["wrong_product"]: problems.append((80, "wrong_product", f'손님이 말한 것과 다른 상품의 견적 {cur["wrong_product"]}건'))
    for nm in empty: problems.append((70, f"refused_{nm}", f'{nm} A·B 품절, 1시간 매입 거절 {cur[f"refused_{nm}"]}번'))
    if cur["quote_rate"] is not None and prev["quote_rate"] and cur["quote_rate"] < 0.8 * prev["quote_rate"]: problems.append((60, "quote_rate", f'견적 비율 {prev["quote_rate"]} → {cur["quote_rate"]}'))
    fun = jl(root / "hq" / "funnel.jsonl", 1)
    if fun and fun[0].get("leaks") and not fun[0].get("warning") and now - fun[0].get("ts", 0) < 2 * 3600:
        lk = fun[0]["leaks"][0]
        problems.append((65, {"품목 없음": "f_missing_rate", "우리 품목 품절": "f_stockout_loss", "견적 후 이탈": "f_quote_drop", "남이 더 쌈": "f_cheaper_loss",
                              "견적 못 줌": "f_no_quote", "결제 실패": "f_pay_fail", "다른 품목 따로 삼": "f_other_item"}.get(lk["leak"], "f_buy_rate"),
                         f'손님 흐름 1위 누수: {lk["leak"]} {lk["people"]}명({round(100 * lk["share"])}%), 다른 가게로 {lk["to_rivals"]}명 · 고칠 곳 {lk["fix"]}'))
    if cur["dict_differs"]: problems.append((50, "dict_differs", f'사전과 응대가 다르게 본 건 {cur["dict_differs"]}'))
    if cur["cheaper_rivals"]: problems.append((40, "cheaper_rivals", f'같은 등급에서 우리보다 싼 경쟁 광고 {cur["cheaper_rivals"]}건'))
    if cur["post_429"] > 1: problems.append((30, "post_429", f'게시 거절 {cur["post_429"]}번'))
    if cur["missing_top"]: problems.append((20, "missing_visits", "손님이 찾은 없는 품목 상위: " + ", ".join(f"{k} {n}" for k, n in cur["missing_top"][:3])))
    log = jl(root / "hq" / "improve_log.jsonl")
    open_ = [r for r in log if r.get("event") == "change" and not any(x.get("event") == "verdict" and x.get("ref") == r["ts"] for x in log)]
    verdicts = []
    for r in open_:                                        # an hour on: did the number it meant to move move?
        if now - r["ts"] < 3600: continue
        k, before = r.get("metric"), r.get("baseline")
        after = measure(root, r["ts"], min(now, r["ts"] + 3600)).get(k)
        good_up = k in ("sales", "revenue", "visits", "stock_units", "quoted", "quote_rate", "bought", "posts", "f_buy_rate", "f_post_coverage") or k.startswith(("bought_", "sold_"))
        v = "no number" if not all(isinstance(x, (int, float)) for x in (before, after)) else ("kept: moved the right way" if (after > before if good_up else after < before) else "no effect" if after == before else "worse")
        verdicts.append({"ref": r["ts"], "problem": r.get("problem"), "metric": k, "before": before, "after": after, "verdict": v})
    working = {r.get("metric") for r in open_ if now - r["ts"] < 3600}
    # 13주차 5): the share of the last day's verdicts that could not say (no number), and human changes logged with no judge
    v24 = [x for x in log if x.get("event") == "verdict" and x.get("ts", 0) > now - 86400]
    h24 = [e for e in jl(root / "hq" / "changes.jsonl") if e.get("event") == "human" and e.get("ts", 0) > now - 86400]
    cur["verdict_unclear"] = {"rate": round(sum(x.get("verdict") == "no number" for x in v24) / len(v24), 2) if v24 else None, "of": len(v24),
                              "changes_without_judge": sum(not e.get("judge") for e in h24), "changes_24h": len(h24)}
    todo = [p for p in sorted(problems, reverse=True) if p[1] not in working]
    return {"at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "now": cur, "hour_before": prev, "focus_out_of_stock": empty,
            "problems": [{"weight": w, "metric": k, "what": t} for w, k, t in sorted(problems, reverse=True)],
            "next": todo[0][1] if todo else None, "being_worked": sorted(working), "verdicts_due": verdicts}


def log_change(root, row):
    """13주차 5): a change names its success value, stop value and verdict time, or it is not logged (baseline: measured here)."""
    miss = [k for k in ("metric", "success", "stop", "verdict_at") if row.get(k) in (None, "")]
    if miss: raise SystemExit(f"판정 항목 없음: {', '.join(miss)}")
    root, now = Path(root), time.time()
    row = dict(row, event="change", ts=int(now), at=time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)),
               baseline=measure(root, now - 3600, now).get(row.get("metric")), baseline_3h=measure(root, now - 3 * 3600, now).get(row.get("metric")))
    with open(root / "hq" / "improve_log.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def log_verdicts(root, verdicts):
    now = time.time()
    with open(Path(root) / "hq" / "improve_log.jsonl", "a", encoding="utf-8") as f:
        for v in verdicts: f.write(json.dumps(dict(v, event="verdict", ts=int(now)), ensure_ascii=False) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--log"); ap.add_argument("--close", action="store_true", help="write the due verdicts")
    a = ap.parse_args()
    if a.log: print(json.dumps(log_change(a.dir, json.loads(a.log)), ensure_ascii=False))
    else:
        b = board(a.dir)
        if a.close and b["verdicts_due"]: log_verdicts(a.dir, b["verdicts_due"])
        print(json.dumps(b, ensure_ascii=False, indent=1))
