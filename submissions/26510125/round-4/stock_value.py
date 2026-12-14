"""Clearance value = cash + Σ(stock unit's grade median × 0.964): what the shop would score if it sold everything now.
Units come from card.json (the kit's own listing: name (SKU) · grade · price · hours); medians from the public ledger.
Run: python stock_value.py  -> one line, appended to logs/stock_value.jsonl"""
import json, re, statistics, time, urllib.request, collections
now = time.time(); es = []; after = -500
for _ in range(40):
    l = json.load(urllib.request.urlopen(f'https://market.ourolabs.ai/api/ledger?after={after}', timeout=30))
    chunk = l if isinstance(l, list) else next(v for v in l.values() if isinstance(v, list))
    if not chunk: break
    es = chunk + es
    if chunk[0]['ts'] < 1795700000 or chunk[0]['seq'] <= 1: break
    after = max(0, chunk[0]['seq'] - 501)
med = collections.defaultdict(list)
for e in es:
    d = e.get('data', {})
    if e.get('kind') == 'settle' and d.get('amount') and now - e['ts'] < 31 * 3600: med[(d.get('sku'), d.get('grade'))].append(d['amount'])
# units in stock = bought (supply) - settled - expired, from the public ledger since the round began (the card no longer lists units)
units_by = {}; sold = set(); gone = set()
import re as _re
urls = set(_re.findall(r'shop joined as yeonsong2 at (https://\S+?)[,\s]', open('logs/agent-kit.log', errors='ignore').read()))
for e in es:
    d = e.get('data', {}); k = e.get('kind')
    if k == 'supply' and d.get('shop') == 'yeonsong2':
        for u in d.get('units', []): units_by[u] = (d['sku'], e['ts'])
    elif k == 'settle' and d.get('shop') in urls: sold.add(d.get('unit'))
    elif k == 'expire' and d.get('shop') == 'yeonsong2': gone.update(d.get('units', []))
stock = {u: v for u, v in units_by.items() if u not in sold and u not in gone}
grade_of = {}
for sku, g, price in re.findall(r'\((G[0-9a-f]{8})\) · ([ABC])등급 · ([\d,]+)크레딧', json.load(open('card.json', encoding='utf-8'))['description']): grade_of[sku] = (g, int(price.replace(',', '')))
val = 0; nomed = 0; by = collections.Counter(); units = list(stock)
for u, (sku, ts) in stock.items():
    g, price = grade_of.get(sku, ('B', 0)); by[g] += 1
    m = med.get((sku, g))
    if m: val += statistics.median(m) * 0.964
    else: val += price * 0.964; nomed += 1
req = urllib.request.Request('https://rpc-testnet.maroo.io', data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance",
      "params": ['0x9BFA3bC11896f64439Cc6470861DA9b01a2f11B8', 'latest']}).encode(), headers={"content-type": "application/json", "user-agent": "Mozilla/5.0"})
cash = int(json.load(urllib.request.urlopen(req, timeout=30))['result'], 16) // 1000000000000000   # the shop's credits live on chain (1 credit = 1e15 wei)
print(f"stock (ledger): {len(units)} units {dict(by)} | stock value Σ(grade median×0.964) {val:,.0f} ({nomed} priced by listing) | cash (chain) {cash:,} | clearance value {cash + val:,.0f}" if cash else f"stock {len(units)} value {val:,.0f}; cash unknown")
with open('logs/stock_value.jsonl', 'a') as f: f.write(json.dumps({'ts': int(now), 'units': len(units), 'grades': dict(by), 'stock_value': int(val), 'cash': cash}) + '\n')
