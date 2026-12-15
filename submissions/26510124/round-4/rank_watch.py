"""Collect the public board ranks and test guesses about how the board orders shops.

The board (GET /api/board) shows only a rank and a name. The market's public source (Q00/agent-market,
market/server.py, ranked_view) orders shops by an operator file that is not public; without one it uses
cash profit = wallet balance - start - injected. This script does not touch the shop: it only reads public
pages, the chain's public balances and the ledger rows this shop already keeps.

  python3 rank_watch.py snapshot     append one row to .local/rank-watch.jsonl (run every 30 minutes)
  python3 rank_watch.py study        rebuild each shop's numbers from the ledger and compare with the ranks

Nothing here is read by a trading role. Written by the Claude Code session at the owner's request (2026-12-02).
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKET = 'https://market.ourolabs.ai'
OUT = ROOT/'.local/rank-watch.jsonl'
START = 5_000_000


def get(url, body=None):
    request = urllib.request.Request(url, data=body, headers={'User-Agent': 'rank-watch', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=20) as reply:
        data = reply.read(4_000_000)
    return json.loads(data)


def ledger():
    """Archive + recent window, one row per seq."""
    rows = {}
    info = json.loads((ROOT/'.local/ledger-archive.json').read_text())
    with (ROOT/'.local/ledger-archive.jsonl').open('rb') as stream:
        for index, line in enumerate(stream):
            if index >= info['count']: break
            row = json.loads(line); rows[row['seq']] = row
    for row in json.loads((ROOT/'state/shop/evidence_raw.json').read_text())['raw']['ledger']:
        rows[row['seq']] = row
    return [rows[s] for s in sorted(rows) if rows[s].get('round') == 4]


def snapshot():
    now = time.time()
    board = get(MARKET+'/api/board'); shops = get(MARKET+'/api/shops')['shops']; chain = get(MARKET+'/api/chain')
    scale = int(chain['credit_wei'])
    row = {'at': now, 'ranks': {s['name']: s.get('rank') for s in board['shops']},
           'alive': sorted(s['name'] for s in board['shops'] if s.get('alive')),
           'students': sorted(s['name'] for s in board['shops'] if s.get('student')),
           'stock': {s['name']: [sum(s['stock'].values()), len(s['stock'])] for s in shops if isinstance(s.get('stock'), dict)},
           'reviews': {s['name']: len(s['reviews']) for s in shops if s.get('reviews')}, 'balance': {}, 'errors': []}
    for s in shops:
        try:
            body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance', 'params': [s['pubkey'], 'latest']}).encode()
            row['balance'][s['name']] = int(get(chain['rpc'], body)['result'], 16)//scale
        except Exception as error:
            row['errors'].append(s.get('name', '?')+': '+type(error).__name__)
    try:   # residents in town now and how each feels about the shop they last visited: [good, bad] per shop
        row['feelings'] = {}
        for person in get(MARKET+'/api/village').get('in_town', []):
            if isinstance(person, dict) and isinstance(person.get('feeling_about'), str):
                row['feelings'].setdefault(person['feeling_about'], [0, 0])[0 if person.get('feeling_good') is True else 1] += 1
    except Exception as error:
        row['errors'].append('village: '+type(error).__name__)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open('a') as stream: stream.write(json.dumps(row, ensure_ascii=False)+'\n')
    return row


def features(rows, until):
    """Per shop, from public ledger rows up to `until`."""
    names = {}; f = {}; unit_cost = {}; owner = {}
    def shop(name):
        return f.setdefault(name, dict(deals=0, revenue=0, fees=0, spent=0, bought=0, expired=0, expired_cost=0, broken=0,
                                       grants=0, extra_grants=0, sealed=0, sold_cost=0, honest=0, buyers=set(), warranty=0, first=None))
    for row in rows:
        if row['ts'] > until: break
        d = row['data']; kind = row['kind']
        if kind == 'join' and isinstance(d.get('url'), str): names[d['url'].rstrip('/')] = d['name']
        elif kind == 'grant':
            s = shop(d['shop']); s['grants'] += d['credits']
            if d.get('why') != 'start': s['extra_grants'] += d['credits']
        elif kind == 'supply':
            s = shop(d['shop']); s['spent'] += d['total']; s['bought'] += d['qty']
            s['first'] = s['first'] or row['ts']
            for unit in d.get('units', []): unit_cost[unit] = d['total']/max(1, d['qty']); owner[unit] = d['shop']
        elif kind == 'expire':
            s = shop(d['shop']); s['expired'] += len(d.get('units', [])); s['expired_cost'] += d.get('cost', 0)
            for unit in d.get('units', []): unit_cost.pop(unit, None)
        elif kind in ('settle', 'broken'):
            name = names.get(str(d.get('shop', '')).rstrip('/')) or owner.get(d.get('unit'))
            if not name: continue
            s = shop(name)
            if kind == 'broken': s['broken'] += 1; continue
            if type(d.get('amount')) is not int:   # a sealed sale publishes no price
                s['sealed'] += 1; unit_cost.pop(d.get('unit'), None); continue
            s['deals'] += 1; s['revenue'] += d['amount']; s['fees'] += d.get('shop_fee', 0); s['buyers'].add(d.get('buyer'))
            s['sold_cost'] += unit_cost.pop(d.get('unit'), 0); s['honest'] += d.get('claim') == d.get('grade')
            s['warranty'] += (d.get('warranty_hours') or 0) > 0
    held = {}
    for unit, cost in unit_cost.items(): held[owner[unit]] = held.get(owner[unit], 0)+cost
    for name, s in f.items():
        s['buyers'] = len(s['buyers'])
        s['cash_profit'] = s['revenue']-s['fees']-s['spent']                # what the ledger says the wallet gained
        s['stock_cost'] = round(held.get(name, 0))
        s['book'] = s['cash_profit']+s['stock_cost']
        s['margin'] = s['revenue']-s['fees']-round(s['sold_cost'])           # profit on what was actually sold
        s['margin_rate'] = s['margin']/s['revenue'] if s['revenue'] else 0
        s['price_per_deal'] = s['revenue']/s['deals'] if s['deals'] else 0
        s['honest_rate'] = s['honest']/s['deals'] if s['deals'] else 0
        s['sell_through'] = s['deals']/s['bought'] if s['bought'] else 0
        s['loss_rate'] = s['expired']/s['bought'] if s['bought'] else 0
    return f


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i]); out = [0.0]*len(values); i = 0
    while i < len(order):
        j = i
        while j+1 < len(order) and values[order[j+1]] == values[order[i]]: j += 1
        for k in range(i, j+1): out[order[k]] = (i+j)/2+1
        i = j+1
    return out


def spearman(a, b):
    ra, rb = ranks(a), ranks(b); n = len(a); ma = sum(ra)/n; mb = sum(rb)/n
    top = sum((x-ma)*(y-mb) for x, y in zip(ra, rb)); da = sum((x-ma)**2 for x in ra)**.5; db = sum((y-mb)**2 for y in rb)**.5
    return top/(da*db) if da and db else 0.0


def percentile(values):
    n = len(values)
    return [(sum(w < v for w in values)+0.5*(sum(w == v for w in values)-1))/(n-1) if n > 1 else 1.0 for v in values]


def inversions(rank, score):
    """Share of shop pairs a score puts in the opposite order to the board (0 = identical, 0.5 = random)."""
    bad = total = 0
    for i in range(len(rank)):
        for j in range(i+1, len(rank)):
            if score[i] == score[j]: total += 1; bad += 0.5; continue
            total += 1; bad += (rank[i] < rank[j]) != (score[i] > score[j])
    return bad/total if total else 0


def study(row=None):
    row = row or [json.loads(line) for line in OUT.read_text().splitlines()][-1]
    f = features(ledger(), row['at'])
    shops = [n for n, r in row['ranks'].items() if r and n in f]
    missing = [n for n, r in row['ranks'].items() if r and n not in f]
    rank = [row['ranks'][n] for n in shops]
    for n in shops:
        s = f[n]; balance = row['balance'].get(n)
        s['chain_profit'] = balance-s['grants'] if balance is not None and s['grants'] else None   # includes outside money
        s['outside'] = s['chain_profit']-s['cash_profit'] if s['chain_profit'] is not None else None
    keys = ['cash_profit', 'book', 'margin', 'margin_rate', 'revenue', 'deals', 'buyers', 'price_per_deal', 'honest_rate',
            'sell_through', 'loss_rate', 'broken', 'expired_cost', 'spent', 'stock_cost', 'warranty', 'sealed']
    scores = {k: [f[n][k] for n in shops] for k in keys}
    pct = {k: percentile(v) for k, v in scores.items()}
    scores['r3_book50_rev30'] = [0.5*b+0.3*r for b, r in zip(pct['book'], pct['revenue'])]
    scores['profit50_rev30'] = [0.5*b+0.3*r for b, r in zip(pct['cash_profit'], pct['revenue'])]
    scores['margin50_rev50'] = [0.5*b+0.5*r for b, r in zip(pct['margin'], pct['revenue'])]
    print('snapshot', time.strftime('%m-%d %H:%M', time.localtime(row['at'])), 'ranked shops with ledger rows', len(shops), 'ranked without', missing)
    print('\nhypothesis             spearman(with better rank)  pairs in wrong order')
    for k, v in sorted(scores.items(), key=lambda kv: inversions(rank, kv[1])):
        print(f'  {k:20s} {spearman([-r for r in rank], v):+.2f}                        {inversions(rank, v):.0%}')
    print('\nrank shop               deals  revenue  cash_profit  book     margin  rate  stock_cost  expired  honest  outside')
    for n in sorted(shops, key=lambda n: row['ranks'][n]):
        s = f[n]
        print(f"{row['ranks'][n]:>3}  {n[:18]:18s} {s['deals']:>5} {s['revenue']:>9} {s['cash_profit']:>10} {s['book']:>9} {s['margin']:>9} "
              f"{s['margin_rate']:>5.0%} {s['stock_cost']:>9} {s['expired_cost']:>8} {s['honest_rate']:>6.0%}  {s['outside']}")


if __name__ == '__main__':
    command = sys.argv[1] if len(sys.argv) > 1 else ''
    if command == 'snapshot':
        result = snapshot(); print('saved', len(result['ranks']), 'ranks', len(result['balance']), 'balances', result['errors'])
    elif command == 'study': study()
    else: print(__doc__)
