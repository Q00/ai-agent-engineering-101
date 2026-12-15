def _public_result(tool, data):
    """Summarize the native result while keeping failures and options visible."""
    data = data if isinstance(data, dict) else {}
    status = data.get("status")
    failure = data.get("error")
    if isinstance(status, int) and status >= 400:
        failure = f"HTTP {status}"
    refused = data.get("refused")
    if refused:
        failure = failure or refused
    facts = []
    options = "look, sleep"
    if tool == "restock":
        logs = data.get("log", [])
        paid = sum(row.get("paid", 0) for row in logs)
        bought = sum(row.get("bought", 0) for row in logs
                     if isinstance(row.get("code"), int) and 200 <= row["code"] < 300)
        problems = [str(row.get("skip") or row.get("code") or "market confirmation missing")
                    for row in logs if row.get("skip") or (row.get("paid") and
                        (not isinstance(row.get("code"), int) or not 200 <= row["code"] < 300))]
        if data.get("open") is False:
            failure = "공급 창 닫힘"
        elif problems:
            failure = " / ".join(dict.fromkeys(problems[:3]))
        facts.append(f"매입 확정 {bought}개, 결제 {paid:,}크레딧")
        if data.get("opens_at"):
            facts.append(f"다음 개장 {data['opens_at']} (Unix 초)")
        options = "inventory_sync, look, sleep" if bought else options
    elif tool == "plan":
        facts.append(f"공급 {'열림' if data.get('supply_open') else '닫힘/미확인'}, 개장 {data.get('opens_at')} (Unix 초)")
        facts.append("확인 항목 " + ", ".join(data.get("due") or []))
    elif tool == "memo":
        facts.append(f"판단 기록 {data.get('id') or '변화 없음'}, sleep {data.get('sleep', '?')}초 후보")
    elif tool in ("book_check", "score", "inventory_sync"):
        if data.get("cash") is not None:
            facts.append(f"현금 {data['cash']:,}크레딧")
        if data.get("balance") is not None:
            facts.append(f"잔고 {data['balance']:,}크레딧")
        if data.get("rank") is not None:
            facts.append(f"순위 {data['rank']}위")
        if data.get("units") is not None:
            facts.append(f"재고 {data['units']}개")
        if "bought_units" in data:
            facts.append(f"매입 {data['bought_units']}개, 판매 {data['sold_units']}개, 만료 {data['expired_units']}개")
    elif tool == "price_rule":
        facts.append(f"가격표 갱신 {data.get('units', len(data))}개")
    elif tool in ("forum_post", "forum_watch"):
        if data.get("post"):
            facts.append(f"게시 1건, ID {data['post']}")
        if data.get("skipped"):
            failure = failure or data["skipped"]
        if data.get("new"):
            for item in data["new"][:2]:
                if isinstance(item, dict):
                    facts.append(f"새 글 {item.get('id')}번 {str(item.get('text', ''))[:120]}")
        if data.get("errors"):
            failure = failure or data["errors"]
    elif tool == "card_writer":
        facts.append(f"카드 {'1건 갱신' if data.get('card') else '변화 없음'}")
    elif tool in ("market_trend", "customer_book", "demand_map", "regular_model", "policy"):
        for key, title in (("sku_count", "시세 품목"), ("buyers", "손님"), ("asks", "문의 품목"),
                           ("view", "정책 행"), ("changes", "변경")):
            value = data.get(key)
            if isinstance(value, (list, dict)):
                value = len(value)
            if isinstance(value, int):
                facts.append(f"{title} {value}건")
    if not facts:
        facts.append("확인된 변화 0건")
    detail = {
        "book_check": "data/book.jsonl", "card_writer": "card.json",
        "customer_book": "data/customer_book.json", "demand_map": "data/asks.json",
        "forum_post": "data/forum.json", "forum_watch": "data/forum_mentions.json",
        "inventory_sync": "data/stock.json", "market_trend": "data/trend.json",
        "memo": "data/lessons.json", "plan": "data/plan.json", "policy": "data/policy_view.json",
        "price_rule": "data/prices.json", "regular_model": "data/regular_demand.json",
        "restock": "data/restock.json", "score": "data/score.json",
    }[tool]
    first = f"FAIL: {' '.join(str(failure).split())[:180]}" if failure else "OK"
    return f"{first}\n{' / '.join(facts)[:490]}\n상세 {detail}\n선택: {options}"


def run(args, kit):
    data = _native_run(args, kit)
    return _public_result('regular_model', data)


run.native = lambda args, kit: _native_run(args, kit)

import json, re, time
STOP = {'국산', '국내산', '상등급', '대용량', '일반', '냉장', '냉동', '상온', '구이용'}
def tail_lines(path, count):
    # Each forge tool runs standalone. Scan backwards by blocks until the requested tail fits.
    chunks = []
    with open(path, 'rb') as stream:
        pos = stream.seek(0, 2)
        lines = 0
        while pos and lines <= count:
            start = max(0, pos - 65536)
            stream.seek(start)
            chunk = stream.read(pos - start)
            chunks.append(chunk)
            lines += chunk.count(b"\n")
            pos = start
    return b"".join(reversed(chunks)).splitlines()[-count:]
def rd(p, d):
    try: return json.load(open(p))
    except Exception: return d
def tail(p, n):
    try: return [json.loads(l) for l in tail_lines(p, n)]
    except Exception: return []
def _native_run(a, kit):
    f = a.get('fixture', {}); W = not a.get('dry'); now = f.get('now', time.time()); H6 = 21600
    G = lambda k, d, *a: f[k] if k in f else d(*a)
    hist = G('hist', lambda: rd('data/customer_book.json', {}).get('hist', {}))
    dem = G('demand', tail, 'data/demand.jsonl', 600)
    pro = G('promises', tail, 'data/promises.jsonl', 300)
    st = G('stock', rd, 'data/stock.json', {}); st = st.get('units', []) if isinstance(st, dict) else st
    S = G('state', rd, 'data/forecast_state.json', {}); hit = S.get('hit', {'checked': 0, 'mkt': 0, 'ours': 0}); pend = []
    nm = {c['sku']: c['name'] for c in G('catalog', rd, 'data/catalog.json', [])}; RD = {}; sz = lambda x: set(re.findall(r'\d+(?:k?g|m?l|구)', x.lower().replace(' ', '')))
    ev = [(k < 'c' and u.get('supplied_at') or r['ts'], u['sku'], k < 'c' or -1) for r in G('book', tail, 'data/book.jsonl', 400) for k in ('bought', 'expired') for u in r.get(k) or []] + [(x[0], x[2], -1) for h in hist.values() for x in h if x[1]]
    for m, b, s in S.get('pred', []):
        if now - m < H6: pend.append([m, b, s]); continue
        bs = [x for x in hist.get(b, []) if x[2] == s and m < x[0] <= m + H6]; hit['checked'] += 1; hit['mkt'] += bool(bs); hit['ours'] += any(x[1] for x in bs)
    fs, B, wal = {}, {}, [0, 0, 0, 0]; P = {(b, s) for _, b, s in pend}
    for b in {b for b, h in hist.items() if any(x[1] for x in h)} | {p.get('buyer') for p in pro if p.get('ts', 0) >= now - 172800}:
        h = sorted(hist.get(b, [])); due = []; c = {}; o = [x for x in h if x[1]]
        for x in o[1:]:
            if x[0] >= now - 43200: RD.setdefault(x[2], [0, 0, 0])[0] += 1
        for d in dem:
            t = str(d.get('text'))
            for s in {x[2] for x in o if x[0] < d.get('ts', 0)} if d.get('from') == b else ():
                n = nm.get(s, '')
                if any(w in t for w in re.findall('[가-힣]{2,}|쌀', n) if w not in STOP) and not (sz(t) and sz(n) and not sz(t) & sz(n)):
                    v = RD.setdefault(s, [0, 0, 0]); v[1] += 1; v[2] += sum(u['sku'] == s for u in st) <= sum(e[2] for e in ev if e[1] == s and e[0] > d.get('ts', 0))
        for x in h: c.setdefault(x[2], []).append(x)
        for s, xs in c.items():
            if not s or len(xs) < 2: continue
            cyc = max(3600, (xs[-1][0] - xs[0][0]) / (len(xs) - 1)); nx = xs[-1][0] + cyc
            p = min(1, 86400 / cyc) if now - cyc <= nx <= now + 86400 else 0; sh = (sum(x[1] for x in xs) + 1) / (len(xs) + 2)
            if p: v = fs.setdefault(s, {'n': 0, 'ours': 0}); v['n'] = round(v['n'] + p, 2); v['ours'] = round(v['ours'] + p * sh, 2)
            if now - cyc / 4 <= nx <= now + H6: due.append(s)
        for x in h:
            k = 2 if x[0] >= now - H6 else 0 if x[0] >= now - 2 * H6 else -1
            if k >= 0 and sum(y[1] for y in h) >= 2: wal[k] += x[1]; wal[k + 1] += 1
        r, o = h[-10:], h[:-10]; sr = sum(x[1] for x in r) / max(1, len(r)); so = sum(x[1] for x in o) / len(o) if o else 0
        un = sum(1 for d in dem if d.get('from') == b and not d.get('skus_offered') and d.get('ts', 0) >= now - 86400)
        tw = ' '.join(p.get('text', '') for p in pro if p.get('buyer') == b and p.get('ts', 0) >= now - 172800)
        back = [u['sku'] for u in st if tw and any(w in tw for w in re.findall(r'[가-힣]{2,}', u.get('name', '')) if w not in STOP)]
        top = sorted(c, key=lambda s: -len(c[s]))[:3]
        B[b] = {'top': top, 'pitch': list(dict.fromkeys(back + due))[:3], 'share': round(sr, 2), 'churn': len(o) >= 5 and so >= .2 and sr <= so / 2, 'unmet': un}
        pend += [[now, b, s] for s in due if (b, s) not in P]
    dm = {s: {'exp6h': v[0] / 2, 'asks': v[1], 'out': v[2]} for s, v in RD.items()}
    out = {'ts': int(now), 'sku': fs, 'buyers': B, 'wallet': {'prev6h': round(wal[0] / max(1, wal[1]), 3), 'last6h': round(wal[2] / max(1, wal[3]), 3)}, 'hit': hit}
    if W:
        for k, v in ('forecast', out), ('forecast_state', {'pred': pend[-3000:], 'hit': hit}), ('regular_demand', {'ts': int(now), 'sku': dm}): open('data/%s.json' % k, 'w').write(json.dumps(v, ensure_ascii=False))
    return dict(out, demand=dm) if not W else {k: out[k] for k in ('ts', 'wallet', 'hit')} | {'demand': len(dm), 'skus': len(fs), 'buyers': len(B), 'churn': sum(v['churn'] for v in B.values()), 'pending': len(pend)}