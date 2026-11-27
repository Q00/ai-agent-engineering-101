#!/usr/bin/env python3
"""True P&L from the public ledger (review 11-27: cash had been rising by running stock down, not by profit).

    .venv/bin/python ops/pnl.py                      shops over 6/24/48 h: gross margin, expiry, fees, NET, inventory and cash change
    .venv/bin/python ops/pnl.py --sku yms979 48      one shop's SKUs: bought, sold, expired, price and cost over list, NET

Every unit's cost comes from its supply record, so a sale's margin and an expired unit's loss are exact; the fee is the
market's 1% + 210 a sale. Use it before judging a rival ("cash is rising") or a product line ("it sells a lot")."""
import json, sqlite3, sys, time, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import status as S
cfg = S.config()
db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
now = time.time()
cat = {s: (n, lp, h) for s, n, lp, h in db.execute("select sku,name,list_price,shelf_hours from catalog")}
unit = {}
E = []
for t, k, x in db.execute("select ts,kind,data from ledger where kind in ('supply','expire','settle') order by ts"):
    d = json.loads(x)
    if k == 'supply':
        us = d.get('units') or []
        c = d.get('total', 0) / max(len(us), 1)
        for u in us: unit[u] = (d.get('shop'), c, d.get('sku'))
        E.append((t, d.get('shop'), 'buy', d.get('total', 0), len(us), d.get('sku')))
    elif k == 'expire':
        for u in d.get('units') or []:
            if u in unit: E.append((t, unit[u][0], 'exp', unit[u][1], 1, unit[u][2]))
    else:
        u = d.get('unit')
        if u in unit and 'amount' in d:
            E.append((t, unit[u][0], 'sell', d['amount'], 1, unit[u][2], unit[u][1], d.get('grade')))
def pnl(shop, h):
    r = collections.Counter()
    for e in E:
        if e[1] != shop or e[0] < now - h * 3600: continue
        if e[2] == 'buy': r['buy_u'] += e[4]; r['buy'] += e[3]
        elif e[2] == 'exp': r['exp_u'] += 1; r['exp'] += e[3]
        else:
            r['sold_u'] += 1; r['rev'] += e[3]; r['cogs'] += e[6]; r['fee'] += e[3] // 100 + 210
    r['gross'] = r['rev'] - r['cogs']; r['net'] = r['gross'] - r['exp'] - r['fee']
    r['inv_change'] = r['buy'] - r['cogs'] - r['exp']; r['cash_change'] = r['rev'] - r['fee'] - r['buy']
    return r
def sku_table(shop, h, top=45):
    r = collections.defaultdict(collections.Counter)
    for e in E:
        if e[1] != shop or e[0] < now - h * 3600: continue
        s = e[5]
        if e[2] == 'buy': r[s]['buy_u'] += e[4]; r[s]['buy'] += e[3]
        elif e[2] == 'exp': r[s]['exp_u'] += 1; r[s]['exp'] += e[3]
        else:
            r[s]['sold_u'] += 1; r[s]['rev'] += e[3]; r[s]['cogs'] += e[6]; r[s]['fee'] += e[3] // 100 + 210
            r[s]['c_u'] += e[7] == 'C'
    rows = []
    for s, x in r.items():
        net = x['rev'] - x['cogs'] - x['fee'] - x['exp']
        rows.append((net, s, x))
    rows.sort(reverse=True)
    print(f"{'sku':24s} {'life':>5} {'buy':>4} {'sold':>4} {'C':>3} {'exp':>4} {'price/list':>10} {'cost/list':>9} {'gross':>8} {'fee':>7} {'expired':>8} {'NET':>8}")
    tot = 0
    for net, s, x in rows:
        n, lp, hh = cat.get(s, ('?', 1, 0))
        tot += net
        print(f"{n[:24]:24s} {hh or 0:5d} {x['buy_u']:4d} {x['sold_u']:4d} {x['c_u']:3d} {x['exp_u']:4d} {(x['rev']/max(x['sold_u'],1)/lp):10.2f} {((x['cogs']+x['exp'])/max(x['sold_u']+x['exp_u'],1)/lp):9.2f} {int(x['rev']-x['cogs']):8,} {int(x['fee']):7,} {int(x['exp']):8,} {int(net):8,}")
    print('TOTAL NET', int(tot), 'SKUs', len(rows), 'profitable', sum(1 for r_ in rows if r_[0] > 0), 'sum of losers', int(sum(r_[0] for r_ in rows if r_[0] < 0)), 'sum of winners', int(sum(r_[0] for r_ in rows if r_[0] > 0)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--sku":
        sku_table(sys.argv[2] if len(sys.argv) > 2 else "yms979", float(sys.argv[3]) if len(sys.argv) > 3 else 48)
        sys.exit(0)
    shops = sys.argv[1:] or ['yms979', 'SUNGJINHO', '골목상회', 'ddolcom 만물상', '정직한 Daintlab마트', '아마-ZONE', 'dariaklt', 'olstjr']
    for h in (6, 24, 48):
        print(f"=== last {h} h")
        print(f"{'shop':16s} {'sold':>5} {'rev':>9} {'gross':>8} {'gm%':>5} {'exp_u':>5} {'expired':>8} {'fees':>7} {'NET':>8} {'bought':>9} {'inv chg':>9} {'cash chg':>9}")
        for s in shops:
            r = pnl(s, h)
            if not r['sold_u'] and not r['buy_u']: continue
            print(f"{s[:16]:16s} {r['sold_u']:5d} {int(r['rev']):9,} {int(r['gross']):8,} {100*r['gross']/max(r['rev'],1):5.1f} {r['exp_u']:5d} {int(r['exp']):8,} {int(r['fee']):7,} {int(r['net']):8,} {int(r['buy']):9,} {int(r['inv_change']):+9,} {int(r['cash_change']):+9,}")
