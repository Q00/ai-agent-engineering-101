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
    return _public_result('market_trend', data)


run.native = lambda args, kit: _native_run(args, kit)

import os,json,time,statistics,httpx

def _native_run(args,kit):
 f=args.get('fixture',{}); dry=args.get('dry',False); has='old' in f
 old=f.get('old') if has else (json.load(open('data/trend.json')) if os.path.exists('data/trend.json') else {})
 counts=old.get('counts',{}); amounts=old.get('amounts',{}); cursor=old.get('cursor',0 if has else 29000)
 events=f.get('events')
 hydrate = None
 if events is None:
  from runpy import run_path
  hydrate = run_path('../meta/agent/sealed_ledger.py')['hydrate']
  events=[]; after=cursor
  for _ in range(40):
   r=httpx.get(kit.market+'/api/ledger',params={'after':after},timeout=20); r.raise_for_status(); p=r.json()
   if not p: break
   events+=p; after=p[-1]['seq']
   if len(p)<500: break
 now=int(time.time())
 for e in events:
  d=e.get('data',{}); ts=e.get('ts',now)
  own = '<shop-public-url>' in str(d.get('shop')) or d.get('shop') == 'lee-sungsoo'
  if hydrate and e.get('kind') == 'settle' and own and 'sealed' in d and ts >= now-21600:
   resolved = hydrate(e, 'data/archive/sealed')
   if resolved is e:
    break  # Retry after refund_check makes the proof available.
   d = resolved['data']
  cursor=max(cursor,e['seq'])
  if e.get('kind')!='settle': continue
  s=d.get('sku')
  if s: counts.setdefault(s,[]).append(ts)
  if s and not own: amounts.setdefault(s, {}).setdefault(d.get('grade', 'C'), []).append([ts, d.get('amount', 0)])
 for s in list(counts): counts[s]=[x for x in counts[s] if x>=now-21600]
 for s in list(amounts):
  for g in list(amounts[s]):
   amounts[s][g]=[x for x in amounts[s][g] if x[0]>=now-10800]
   if not amounts[s][g]: del amounts[s][g]
  if not amounts[s]: del amounts[s]
 prices={}
 for s,gs in amounts.items():
  prices[s]={}
  for g,vs in gs.items():
   xs=sorted(x[1] for x in vs); prices[s][g]={'median':statistics.median(xs),'p25':statistics.quantiles(xs,n=4)[0] if len(xs)>=4 else xs[0],'n':len(xs)}
 cat=f.get('catalog')
 if cat is None: cat=json.load(open('data/catalog.json')) if os.path.exists('data/catalog.json') else {}
 if isinstance(cat,list): cat={x.get('sku'):x for x in cat}
 top=[]
 for s,ts in counts.items():
  c=cat.get(s,{})
  if c.get('kind')=='food': top.append({'sku':s,'name':c.get('name',s),'sales_6h':len(ts),'list_price':c.get('list_price',0),'shelf_hours':c.get('shelf_hours',0)})
 top.sort(key=lambda x:x['sales_6h'],reverse=True)
 out={'cursor':cursor,'updated':now,'counts':counts,'amounts':amounts,'prices':prices,'top':top[:12]}
 if not dry:
  os.makedirs('data',exist_ok=True); json.dump(out,open('data/trend.json','w'),ensure_ascii=False)
 if args.get('dry') and args.get('fixture'): return out
 return {'file': 'data/trend.json', 'cursor': out['cursor'], 'sku_count': len(out['prices']),
         'top': [{'sku': str(x['sku'])[:80], 'sales_6h': x['sales_6h']} for x in out['top'][:5]]}