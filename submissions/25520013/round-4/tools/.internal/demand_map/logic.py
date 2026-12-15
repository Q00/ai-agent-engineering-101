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
    return _public_result('demand_map', data)


run.native = lambda args, kit: _native_run(args, kit)

import json, re, time, collections


def demand_rows():
    try:
        with open('data/demand.jsonl', 'rb') as stream:
            for line in stream:
                try:
                    yield json.loads(line)
                except (ValueError, UnicodeError):
                    continue
    except FileNotFoundError:
        return


def rd(p, d):
    try: return json.load(open(p))
    except Exception: return d
def _native_run(a, kit):
    f = a.get('fixture') or {}; now = f.get('now', time.time())
    cnt = (f['trend'] if 'trend' in f else rd('data/trend.json', {})).get('counts', {})
    cat = sorted(((len(cnt[c['sku']]), c['sku'], c.get('name', '')) for c in (f['catalog'] if 'catalog' in f else rd('data/catalog.json', [])) if cnt.get(c['sku'])), reverse=True)
    dem = f['demand'] if 'demand' in f else demand_rows()
    memo = {}; asks = collections.defaultdict(set)
    miss6 = collections.defaultdict(set)
    miss24 = collections.defaultdict(set)
    held_unoffered = collections.Counter()
    def hit(k):
        if k not in memo: memo[k] = next((s for n, s, nm in cat if k in nm), None)
        return memo[k]
    for d in dem:
        if not isinstance(d, dict):
            continue
        ts, buyer = d.get('ts'), d.get('from')
        if type(ts) not in (int, float) or not now - 86400 <= ts <= now:
            continue
        recent = ts >= now - 21600
        q = d.get('q')
        if (isinstance(buyer, str) and buyer.strip() and d.get('skus_offered') == []
                and isinstance(q, dict)):
            for sku, quantity in q.items():
                if not sku or type(quantity) is not int or quantity != 0:
                    continue
                miss24[sku].add(buyer)
                if recent:
                    miss6[sku].add(buyer)
        if not recent:
            continue
        if isinstance(q, dict):
            offered = d.get("skus_offered")
            if not isinstance(buyer, str) or not buyer.strip() or not isinstance(offered, list):
                continue
            for sku, quantity in q.items():
                if type(quantity) is not int or quantity < 0:
                    continue
                if quantity > 0 and sku not in offered:
                    held_unoffered[sku] += 1
                elif (quantity == 0 and not offered) or sku in offered:
                    asks[sku].add(buyer)
            continue
        for w in set(re.findall(r'[가-힣]{2,}', str(d.get('text')))):
            s = hit(w) or (len(w) > 2 and hit(w[:-1]))
            if s: asks[s].add(d.get('from'))
    miss = {sku: {'6h': len(miss6.get(sku, ())), '24h': len(buyers)}
            for sku, buyers in sorted(miss24.items(), key=lambda item: (-len(item[1]), item[0]))}
    out = {'ts': int(now), 'asks': {s: len(b) for s, b in sorted(asks.items(), key=lambda x: -len(x[1])) if len(b) >= 2},
           'miss': miss, 'held_unoffered': dict(held_unoffered)}
    if not a.get('dry'): open('data/asks.json', 'w').write(json.dumps(out))
    return out
