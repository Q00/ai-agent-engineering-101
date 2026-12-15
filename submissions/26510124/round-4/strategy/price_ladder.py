"""Owner's price ladder for B-grade food (2026-12-03); no market calls, no model.

Measured on 2026-12-03 from our own checkouts and the public ledger: we sold B-grade food at a median 58% of
list price while other shops sold the same products at a median 62% (top quarter 68%), and our customers paid
as often at 60-70% of list as at 50-60%. The owner set the rule:

- a product starts at base_percent of list price;
- a unit sold within quick_seconds of reaching the shelf moves the product up step_percent;
- a product with a unit unsold for slow_seconds moves down step_percent;
- never above top_percent, never below the unit's cost floor (min_percent only stops the level drifting).

The stock analyst may still decide a price, but only within one step of the level. Clearance stock is untouched.
"""
import json
from pathlib import Path

from strategy.reactive import read, save

KEYS = ('base_percent', 'step_percent', 'top_percent', 'min_percent', 'quick_seconds', 'slow_seconds')


def rule(config):
    row = config.get('ladder', {})
    if row.get('enabled') is not True: return None
    if (any(type(row.get(k)) is not int for k in KEYS) or not 1 <= row['min_percent'] <= row['base_percent'] <= row['top_percent'] <= 100
            or not 1 <= row['step_percent'] <= 20 or row['quick_seconds'] < 60 or row['slow_seconds'] <= row['quick_seconds']
            or not isinstance(row.get('grades'), list) or not isinstance(row.get('kinds'), list)):
        raise ValueError('Invalid price ladder policy')
    return row


def path(root): return Path(root)/'.local/price-ladder.json'


def key(unit): return str(unit.get('sku'))+':'+str(unit.get('grade'))


def applies(unit, row): return unit.get('grade') in row['grades'] and unit.get('kind') in row['kinds']


def levels(root):
    """Current level per product, for strategy.runtime to attach to the shop's data as data['price_ladder']."""
    book = read(path(root), {})
    return book['levels'] if isinstance(book, dict) and isinstance(book.get('levels'), dict) else {}


def band(unit, data, terms, config):
    """(low, price, high, percent) for a unit on the ladder, else None. Every value is at or above the cost floor."""
    row = rule(config); book = data.get('price_ladder')
    if row is None or not isinstance(book, dict) or 'clearance' in terms or not applies(unit, row): return None
    listing = (data.get('catalog', {}).get(unit.get('sku')) or {}).get('list_price')
    if type(listing) is not int or listing <= 0: return None
    percent = (book.get(key(unit)) or {}).get('percent', row['base_percent'])
    if type(percent) is not int: percent = row['base_percent']
    percent = max(row['min_percent'], min(row['top_percent'], percent)); floor = terms['price_floor']
    at = lambda p: max(floor, (listing*p+99)//100)
    return (at(max(row['min_percent'], percent-row['step_percent'])), at(percent),
            at(min(row['top_percent'], percent+row['step_percent'])), percent)


def step(root, data, now, config):
    """Move levels from what the reconciled observation shows. Caller holds execution_lock. Returns the moves made."""
    row = rule(config)
    if row is None: return []
    at = data.get('observed_at'); proof = data.get('purchase_reconciliation', {})
    if type(at) not in (int, float) or not 0 <= now-at <= 300 or proof.get('checked_at') != at or data.get('errors') != []: return []
    file = path(root); book = read(file, {}) if not file.exists() else read(file)
    if not isinstance(book, dict): raise ValueError('Price ladder unreadable')
    before = json.dumps(book, sort_keys=True)
    table = book.setdefault('levels', {}); watched = book.setdefault('units', {}); moves = []
    held = {u['id']: u for u in data.get('units', []) if isinstance(u, dict) and isinstance(u.get('id'), str)}
    for uid, unit in held.items():
        if unit.get('available') is True and applies(unit, row) and uid not in watched:
            watched[uid] = {'key': key(unit), 'seen_at': now}
    sold = {s.get('unit_id'): s for s in data.get('sales', [])
            if isinstance(s, dict) and s.get('status') == 'settled' and type(s.get('at')) in (int, float)}

    def move(name, delta, why, uid):
        level = table.setdefault(name, {'percent': row['base_percent']})
        new = max(row['min_percent'], min(row['top_percent'], level['percent']+delta))
        if new != level['percent']: moves.append({'at': now, 'key': name, 'from': level['percent'], 'to': new, 'why': why, 'unit_id': uid})
        level.update(percent=new, changed_at=now)

    for uid, seen in list(watched.items()):
        if uid in sold:
            if 0 <= sold[uid]['at']-seen['seen_at'] <= row['quick_seconds']: move(seen['key'], row['step_percent'], 'sold_quickly', uid)
            del watched[uid]
        elif uid not in held: del watched[uid]      # expired or no longer ours: no evidence about the price
    for uid, seen in watched.items():
        if held[uid].get('available') is not True: continue   # a customer holds a checkout for it
        since = max(seen['seen_at'], (table.get(seen['key']) or {}).get('changed_at', 0))
        if now-since >= row['slow_seconds']: move(seen['key'], -row['step_percent'], 'unsold', uid)
    book['history'] = (book.get('history', [])+moves)[-100:]
    if json.dumps(book, sort_keys=True) != before: save(file, book)
    return moves
