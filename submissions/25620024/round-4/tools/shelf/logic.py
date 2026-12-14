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


PUSH_SHARE = 0.97                                    # 12-09 15:2x (diagnosis): sales 16 -> 5 an hour at ref x 1.00; before the push 0.95
PUSH_CORE = ("Gab7c8b3d", "G5c96ee78", "G159be1f8", "G02f9f99c", "G08f8a849", "G3c4127d8")   # 계란 두부 취나물 김치 새청무 쌀2kg


def push_on(path='hq/flags.json'):
    try: return json.load(open(path, encoding='utf-8')).get('push_1209') is True
    except Exception: return False


def shelf(inv, used, now):
    """The sellable stock as lines for the clerk: one line per SKU and grade, with every free unit behind it."""
    rr, pr, lines, cl = ratios(), load_prices(), {}, c_rule()
    co = closeout_stage(closeout_cfg(), now)          # 12-09 owner '승인': 23:30 on 12-14 no new quotes
    if not co['quotes']: return []
    try: MP = json.load(open('policy.json', encoding='utf-8')).get('price', {}).get('min_price_by_sku') or {}
    except Exception: MP = {}
    c_n = {}                                             # free C units of each SKU: the queue a C unit stands in
    for u in inv:
        if str(u.get('grade', '')).upper() == 'C' and str(u.get('unit', '')) not in used: c_n[str(u.get('sku', ''))] = c_n.get(str(u.get('sku', '')), 0) + 1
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
            # owner 11-29: under cost only where not selling loses more. An expired unit returns nothing, so the last hours
            # go down in steps: under 12 h half of cost, under 6 h three tenths, 3 h or less whatever still nets a credit
            # (price - 1% - 210 > 0). Fresh A/B stock and an ordinary haggle keep the usual floor.
            floor = max(300, int(cost * (0.5 if hours >= 6 else 0.3 if hours > 3 else 0)))
            price = min(price, floor)
        elif g == 'C':
            # Owner 11-27: the discount that clears it and no more. What decides is the time each C unit of the SKU has:
            # hours left / C units of it on the shelf. One or two units with a day or more each: the A/B rule (3% under
            # the C market), nothing given away. A queue with under 6 h a unit will not clear before it expires, and an
            # expired unit loses all of its cost: 20% under, down to 55% of cost. Between: the 11-26 rule (10%, 70%).
            n = max(1, c_n.get(sku, 1)); per = 999 if hours is None else hours / n
            under, fl = (0.97, cl['floor_of_cost']) if per >= 24 and n <= 2 else (cl['under_market'], cl['floor_of_cost']) if per >= 6 else (0.80, 0.55)
            floor = max(1000, int(cost * fl))
            price = min(price, max(floor, int((ref or listed * rr['C']) * under)))
            # owner 11-29: one SKU's C queue may be marked down further (policy.price.c_liquidation.by_sku {sku: {extra_off}}),
            # never under the floor: washed rice held 6 C units while the market bought another rice 42 times in six hours
            off = ((cl.get('by_sku') or {}).get(sku) or {}).get('extra_off')
            if off: price = max(floor, int(price * (1 - float(off))))
        # owner 11-29 16:35: a lowest price by SKU and grade (policy.price.min_price_by_sku {sku: {grade: price}}): rice 2kg B sold
        # at 4,403 while the market's B median was 4,805. Not in a unit's clearance hours; never above list.
        # 12-09 14:5x (diagnosis, push_1209): the B cap +4% bought dearer units and cost + 10% put core prices over the market
        # (quote/ref 0.95 -> 1.00, our sales -62% vs market -24%). While the push is on, a core A/B unit sells at the market
        # ref at most, never under cost + fees; no haggle under that price.
        if g in ('A', 'B') and not clear and ref and sku in PUSH_CORE and push_on():
            price = min(price, max(closeout_floor(cost), int(ref * min(ref_share(), PUSH_SHARE)))); floor = min(floor, price)
        mp = (MP.get(sku) or {}).get(g)
        if mp and not clear: price = min(listed, max(price, int(mp)))
        if g == 'C' and not clear and hours is not None and hours < 24:
            floor = min(floor, max(300, int(cost * 0.8))); price = min(price, max(floor, int(cost * 0.8)))
        if co['factor'] < 1:                          # 12-14 20:00/21:30/22:30 markdown, never under cost + fees; no haggle under it
            price = closeout_markdown(price, cost, co['factor']); floor = min(floor, price)
        ln = lines.setdefault((sku, g), {'sku': sku, 'name': str(u.get('name', sku)), 'grade': g, 'units': []})
        ln['units'].append({'unit': unit, 'price': price, 'floor': floor, 'cost': cost, 'hours': hours, 'hold': hold, 'ref': ref,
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
