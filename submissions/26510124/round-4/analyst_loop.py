"""A ReAct loop for the purchase strategist: think, look something up, read the result, think again.

Until 2026-12-08 the strategist answered once from a bundle the harness had chosen for it. A customer's words
reached it only when they shared a word with a product name, so thirty inquiries about fish side dishes never
met "순살 연어 구이", and a product that had taken twenty hours to sell was planned again because the strategist
could not ask how the last unit went. Here it chooses what to look at.

Every tool reads a snapshot taken before the loop starts. Nothing here quotes, pays, signs, posts or writes
shop state; the plan it returns still passes the same harness gates as a single-shot plan (exact source
excerpts, list-price ceiling, cost caps, budget, scarcity rules), and the buyer's own gates after that.
"""
import json
import re
import time

MAX_STEPS = 10          # model turns in one planning run, the plan itself included
RUN_SECONDS = 900       # stop looking and decide after this long
OBSERVATION_CHARS = 6000
RECENT = 72 * 3600
TOOLS = {
    'analyst_requests': 'args {keyword}: what customers, forum buyers and town residents said that contains the keyword '
                        '(each row has the id and text you must cite). Try several words for one need (생선, 고등어, 반찬).',
    'analyst_search_catalog': 'args {query, kind?: "food"|"goods", max_list_price?}: wholesale catalog products whose name or '
                              'category contains any word of the query. A product found here may be cited for any request it really answers.',
    'analyst_market_sales': 'args {sku}: settlements of the product in the last 72 market hours across all shops: count, shops, prices by grade.',
    'analyst_our_record': 'args {sku}: this shop\'s own history with the product: units bought, sold, how long each took, '
                          'grade lost while waiting, units now in stock, and whether the stock brakes would refuse buying it now.',
    'analyst_market_supply': 'args {sku}: how many units other shops hold now and in how many shops.',
    'analyst_customer_feelings': 'args {}: what residents in town now feel about this shop after dealing with it, and the share of good feelings.',
}
FINAL = 'write_note'


def words(text):
    return [w for w in re.findall(r'[가-힣A-Za-z0-9]{1,}', str(text or '').lower()) if w]


class Desk:
    """Read-only answers over one snapshot. `found` collects the products the strategist looked up by name."""

    def __init__(self, inputs, catalog, town=None, ledger=(), own_urls=(), purchases=None, held=(), brake=None, shop=None):
        self.inputs, self.catalog, self.town = inputs, catalog, town or {}
        self.ledger, self.urls = list(ledger), {str(u).rstrip('/') for u in own_urls}
        self.purchases, self.held, self.brake, self.shop = purchases or {}, list(held), brake, shop
        self.market_now = max([r.get('ts', 0) for r in self.ledger if type(r.get('ts')) in (int, float)] or [0])
        self.found = {}

    def product(self, sku):
        item = self.catalog.get(sku)
        return dict({k: item.get(k) for k in ('name', 'kind', 'category', 'list_price')}, sku=sku) if isinstance(item, dict) else None

    def analyst_requests(self, keyword='', **_):
        keyword = str(keyword).strip()
        if len(keyword) < 1: return {'error': 'keyword required'}
        rows = [r for r in self.inputs if keyword in r.get('text', '')]
        by_origin = {}
        for row in rows: by_origin[row['origin']] = by_origin.get(row['origin'], 0)+1
        return {'keyword': keyword, 'matches': len(rows), 'people': len({r['conversation'] for r in rows}), 'by_origin': by_origin,
                'rows': [{'id': r['id'], 'origin': r['origin'], 'text': r['text'][:400]} for r in rows[-12:]]}

    def analyst_search_catalog(self, query='', kind=None, max_list_price=None, **_):
        wanted = [w for w in words(query) if len(w) >= 1]
        if not wanted: return {'error': 'query required'}
        scored = []
        for sku, item in self.catalog.items():
            if not isinstance(item, dict) or (kind in ('food', 'goods') and item.get('kind') != kind): continue
            price = item.get('list_price')
            if type(max_list_price) in (int, float) and (type(price) is not int or price > max_list_price): continue
            text = (str(item.get('name', ''))+' '+str(item.get('category', ''))).lower()
            score = sum(len(w) for w in wanted if w in text)
            if score: scored.append((-score, price if type(price) is int else 10**9, sku))
        rows = []
        for _, _, sku in sorted(scored)[:12]:
            self.found[sku] = self.product(sku); rows.append(self.found[sku])
        return {'query': query, 'matches': len(scored), 'products': rows}

    def analyst_market_sales(self, sku='', **_):
        if sku not in self.catalog: return {'error': 'unknown sku'}
        by_grade, shops, last = {}, set(), None
        for row in self.ledger:
            d = row.get('data') or {}
            if (row.get('kind') != 'settle' or d.get('sku', d.get('item')) != sku or type(d.get('amount')) is not int
                    or not 0 <= self.market_now-row.get('ts', 0) <= RECENT): continue
            by_grade.setdefault(d.get('grade'), []).append(d['amount']); shops.add(str(d.get('shop', '')).rstrip('/'))
            last = max(last or 0, row['ts'])
        summary = {g: {'sales': len(v), 'low': min(v), 'median': sorted(v)[(len(v)-1)//2], 'high': max(v)} for g, v in by_grade.items()}
        return {'product': self.product(sku), 'hours': 72, 'sales': sum(len(v) for v in by_grade.values()), 'shops': len(shops),
                'by_grade': summary, 'hours_since_last_sale': None if last is None else round((self.market_now-last)/3600, 1)}

    def analyst_our_record(self, sku='', **_):
        if sku not in self.catalog: return {'error': 'unknown sku'}
        bought = {}
        for record in self.purchases.values():
            if not isinstance(record, dict) or record.get('status') != 'confirmed': continue
            for unit in (record.get('result') or {}).get('units', []):
                if unit.get('sku') == sku:
                    bought[unit['unit']] = {'at': unit.get('supplied_at'), 'grade': unit.get('grade'),
                                            'cost': (record.get('quote_response') or {}).get('total')}
        sales = []
        for row in self.ledger:
            d = row.get('data') or {}
            unit = bought.get(d.get('unit'))
            if row.get('kind') == 'settle' and unit and str(d.get('shop', '')).rstrip('/') in self.urls and type(d.get('amount')) is int:
                sales.append({'hours_ago': round((self.market_now-row['ts'])/3600, 1), 'hours_to_sell': round((row['ts']-unit['at'])/3600, 1),
                              'bought_grade': unit['grade'], 'sold_grade': d.get('grade'), 'cost': unit['cost'], 'price': d['amount']})
        out = {'product': self.product(sku), 'units_bought': len(bought), 'units_sold': len(sales), 'sales': sales[-6:],
               'in_stock_now': sum(1 for u in self.held if u.get('sku') == sku), 'stock_total_now': len(self.held)}
        if self.brake:
            try: out['buying_refused_now_because'] = self.brake(sku)
            except Exception as error: out['buying_refused_now_because'] = 'unknown: '+type(error).__name__
        return out

    def analyst_market_supply(self, sku='', **_):
        if sku not in self.catalog: return {'error': 'unknown sku'}
        row = (self.town.get('supply') or {}).get(sku) or {}
        return {'product': self.product(sku), 'other_shops_units': row.get('units', 0), 'other_shops': row.get('shops', 0),
                'known': bool(self.town.get('supply'))}

    def analyst_customer_feelings(self, **_):
        ours = [p for p in self.town.get('feelings', []) if isinstance(p, dict)]   # town_watch keeps only those about this shop
        said = {}
        for p in ours: said[p.get('feeling')] = said.get(p.get('feeling'), 0)+1
        return {'residents_in_town_with_a_feeling_about_us': len(ours),
                'good': sum(1 for p in ours if p.get('good') is True), 'bad': sum(1 for p in ours if p.get('good') is not True),
                'what_they_said': sorted(said.items(), key=lambda kv: -kv[1])[:8], 'known': 'feelings' in self.town}


def run(model, system, brief, desk, log=None, clock=time.time, max_steps=MAX_STEPS, run_seconds=RUN_SECONDS):
    """Returns (targets or None, steps). One model turn a step; a tool call is answered from the desk."""
    started = clock(); steps = []
    listing = '\n'.join(f'- {name}: {text}' for name, text in TOOLS.items())
    messages = [{'role': 'system', 'content': system},
                {'role': 'user', 'content': brief+'\n\nLOOK BEFORE YOU DECIDE. You may call these read-only tools, one a turn, and you '
                 'will be shown the result:\n'+listing+f'\nWhen you know enough, return the plan with action "{FINAL}". '
                 f'You have at most {max_steps} turns including the plan. A plan that cites nothing you checked is a guess.'}]
    for index in range(max_steps):
        last = index == max_steps-1 or clock()-started > run_seconds
        if last:
            messages.append({'role': 'user', 'content': f'This is your last turn. Return the plan now with action "{FINAL}".'})
        raw = model.complete(messages, timeout=180)
        move = json.loads(raw)
        name, args = move.get('action'), move.get('args') if isinstance(move.get('args'), dict) else {}
        step = {'step': index+1, 'thought': str(move.get('thought', ''))[:400], 'action': name, 'args': args}
        if name == FINAL:
            steps.append(step)
            if log: log(dict(step, action='analyst_plan', args={'targets': [t.get('sku') for t in args.get('targets', []) if isinstance(t, dict)]}))
            return args.get('targets'), steps
        if str(move.get('thought', '')).startswith('[harness]'):       # the model adapter is pausing; do not spin
            steps.append(step); return None, steps
        tool = getattr(desk, name, None) if name in TOOLS else None
        try: observation = tool(**args) if tool else {'error': 'unknown action', 'allowed': sorted(TOOLS)+[FINAL]}
        except TypeError: observation = {'error': 'bad arguments for '+str(name)}
        text = json.dumps(observation, ensure_ascii=False)[:OBSERVATION_CHARS]
        step['observation'] = text; steps.append(step)
        if log: log(step)
        messages += [{'role': 'assistant', 'content': raw}, {'role': 'user', 'content': 'Observation: '+text}]
        if last: break
    return None, steps


def with_found(inputs, targets, desk):
    """Inputs with the looked-up products added as candidates of the requests the plan cites for them.

    The harness matched a request to products by shared words only. When the strategist found a product by
    searching and cites a request for it, that judgement is recorded here; the excerpt must still be the
    request's exact words, and every price, budget and scarcity gate still runs on the result.
    """
    rows = [dict(r, candidates=list(r.get('candidates', []))) for r in inputs]
    by_id = {r['id']: r for r in rows}
    for target in targets if isinstance(targets, list) else []:
        product = desk.found.get(target.get('sku')) if isinstance(target, dict) else None
        if not product: continue
        for source in target.get('sources', []) if isinstance(target.get('sources'), list) else []:
            row = by_id.get(source.get('id')) if isinstance(source, dict) else None
            if row is not None and target['sku'] not in {c['sku'] for c in row['candidates']}:
                row['candidates'].append(dict(product, found_by='strategist_search'))
    return rows
