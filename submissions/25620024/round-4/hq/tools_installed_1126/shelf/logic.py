"""shelf (재경·SCM): the sellable stock as lines, one per SKU and grade; clearance under 12 h; warranty hours.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_shelf = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('price')
def c_rule():
    """policy.price.c_liquidation (owner 11-26): a C unit is cash waiting on the shelf. Sold units made +2,188 at A,
    +1,314 at B, -134 at C, and C stayed twice as long; the floor of cost + 10% kept C at the price of B."""
    d = {'under_market': 0.90, 'floor_of_cost': 0.70}
    try: d.update(json.load(open('policy.json', encoding='utf-8')).get('price', {}).get('c_liquidation', {}))
    except Exception: pass
    return d


def shelf(inv, used, now):
    """The sellable stock as lines for the clerk: one line per SKU and grade, with every free unit behind it."""
    rr, pr, lines, cl = ratios(), load_prices(), {}, c_rule()
    for u in inv:
        unit, g = str(u.get('unit', '')), str(u.get('grade', '')).upper()
        if not unit or unit in used or g not in ('A', 'B', 'C'): continue
        try: cost, listed = int(float(u['cost'])), int(float(u['list_price']))
        except Exception: continue
        ep = exp_epoch(u.get('expires_at'))
        if ep is not None and ep <= now: continue
        floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))   # cost + 10% + fee + gas; never above list
        sku = str(u.get('sku', ''))
        ref = dyn_ref(pr, sku, g, rr, now)
        price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
        hours = None if ep is None else max(0, int((ep - now) / 3600))
        clear = hours is not None and hours < 12          # clearance (policy v5): an expired unit loses all of its cost
        if clear:
            floor = max(1000, int(cost * (0.7 if hours >= 6 else 0.5)))
            price = min(price, floor)
        elif g == 'C':                                   # 10% under the C market price, never under 70% of cost
            floor = max(1000, int(cost * cl['floor_of_cost']))
            price = min(price, max(floor, int((ref or listed * rr['C']) * cl['under_market'])))
        ln = lines.setdefault((sku, g), {'sku': sku, 'name': str(u.get('name', sku)), 'grade': g, 'units': []})
        ln['units'].append({'unit': unit, 'price': price, 'floor': floor, 'hours': hours, 'hold': hold, 'ref': ref,
                            'cert': u.get('cert'), 'clear': clear})
    out = []
    for i, ln in enumerate(sorted(lines.values(), key=lambda x: (x['name'], x['grade']))):
        ln['units'].sort(key=lambda x: (x['price'], -(x['hours'] or 0)))
        ln['id'] = f'i{i + 1}'
        out.append(ln)
    return out


def for_clerk(lines):
    rows = []
    for ln in lines:
        u = ln['units'][0]
        row = {'id': ln['id'], 'name': ln['name'], 'grade': ln['grade'], 'hours_left': u['hours'], 'price': u['price'],
               'count': len(ln['units'])}
        if ln['grade'] == 'C': row['c'] = True
        if u.get('clear'): row['clearance'] = True
        rows.append(row)
    return rows


def warranty(u):
    """Hours we stand behind a food unit after the sale: a day, or what is left of its shelf life if that is less.
    (Three customers on 11-25 would not buy with 'warranty 0' and a certificate whose grade field is empty: the market
    leaves it empty for food, so the certificate is no longer sent; the grade is in the checkout's claim.)"""
    h = u.get('hours')
    return 0 if h is None else int(max(0, min(24, h)))


def run(args, kit):
    return {'ok': True, 'tool': 'shelf', 'has': ['shelf', 'for_clerk', 'warranty']}
