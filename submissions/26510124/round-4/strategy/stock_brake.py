"""Owner's brakes on buying while stock is not selling (2026-12-08). Reads local files only; no market I/O.

Why: the purchase rules were eased on 12-03/12-04 and nothing tied buying to how fast stock sells. In five days
stock went from 1 to 10 units, the median time to sell from 43 to about 200-300 minutes, one unit came within
hours of expiry, and a product that had taken 20 hours to sell was bought again.

Four rules, each returns a short reason:
  1. stock_full            the shop already holds STOCK_LIMIT units or more
  2. same_product_held     a unit of this product is in stock, unless the product sells fast
                           (at least FAST_SALES own sales in RECENT hours, median of the last three <= FAST_MINUTES)
                           and no held unit of it has already waited longer than FAST_MINUTES
  3. slow_product          the last own sale of this product, within RECENT hours, took more than SLOW_HOURS to
                           sell or sold at a lower grade than it was bought at; or a unit of it bought in the last
                           STALE_HOURS is still unsold after SLOW_HOURS (in stock or expired)
  4. untested products     (never sold by this shop) one at a time; untested goods (they pay storage every hour)
                           only when the buy plan cites a direct customer inquiry for the product
"""
import json
import time
from pathlib import Path

STOCK_LIMIT = 6
FAST_SALES, FAST_MINUTES = 2, 90
SLOW_HOURS = 6
RECENT = 72
STALE_HOURS = 168   # a unit that sat unsold counts against its product for a week (it may have expired meanwhile)
RANK = {'A': 3, 'B': 2, 'C': 1}
REASONS = {'brake_stock_full': 'Stock brake: the shop holds %d units (limit %d); sell before buying' % (0, STOCK_LIMIT),
           'brake_same_product_held': 'Stock brake: this product is already in stock and has not been selling within %d minutes' % FAST_MINUTES,
           'brake_slow_product': 'Stock brake: the last unit of this product took over %d hours to sell or lost a grade first' % SLOW_HOURS,
           'brake_untested_in_stock': 'Stock brake: another product that has never sold here is still in stock; one trial at a time',
           'brake_untested_goods_no_inquiry': 'Stock brake: goods never sold here are bought only after a direct customer inquiry',
           'brake_state_unreadable': 'Stock brake: holdings or sale history could not be read; not buying blind'}


def read(path, limit=40_000_000):
    path = Path(path)
    if path.is_symlink() or path.stat().st_size > limit: raise ValueError('unreadable state file')
    return json.loads(path.read_text())


def load(root):
    """Everything the rules need, from files this shop already keeps. Raises when holdings cannot be known."""
    root = Path(root)
    data = read(root/'state/shop/evidence.json')
    held = [{'sku': u['sku'], 'kind': u.get('kind'), 'supplied_at': u.get('supplied_at')}
            for u in data['units'] if isinstance(u, dict) and isinstance(u.get('sku'), str)]
    if len(held) != len(data['units']): raise ValueError('held unit without a product id')
    catalog = data.get('catalog') if isinstance(data.get('catalog'), dict) else {}
    bought = {}
    for record in read(root/'state/shop/purchases.json').values():
        if not isinstance(record, dict) or record.get('status') != 'confirmed': continue
        for unit in record['result']['units']:
            bought[unit['unit']] = {'sku': unit['sku'], 'grade': unit.get('grade'), 'at': unit['supplied_at']}
    urls = {str(u).rstrip('/') for u in read(root/'.local/ledger-archive.json')['urls']}
    sales, market_now = {}, 0
    for row in read(root/'state/shop/evidence_raw.json')['raw']['ledger']:
        d = row.get('data') or {}; at = row.get('ts')
        if type(at) in (int, float): market_now = max(market_now, at)
        unit = bought.get(d.get('unit'))
        if row.get('kind') != 'settle' or not unit or str(d.get('shop', '')).rstrip('/') not in urls: continue
        sales.setdefault(unit['sku'], []).append({'at': at, 'hold': at-unit['at'],
            'lost_grade': RANK.get(d.get('grade'), 0) < RANK.get(unit['grade'], 0)})
    for rows in sales.values(): rows.sort(key=lambda s: s['at'])
    gone = {d.get('unit') for row in read(root/'state/shop/evidence_raw.json')['raw']['ledger']
            for d in [row.get('data') or {}] if row.get('kind') == 'settle'}
    stale = {u['sku'] for unit, u in bought.items()
             if unit not in gone and SLOW_HOURS*3600 < market_now-u['at'] <= STALE_HOURS*3600}
    asked = set()
    try:
        for target in read(root/'.local/buy-plan.json').get('targets', []):
            if any(isinstance(s, dict) and isinstance(s.get('id'), str) and not s['id'].startswith('town:')
                   for s in target.get('sources', [])): asked.add(target.get('sku'))
    except (OSError, ValueError, TypeError, AttributeError): pass   # no plan means no proven inquiry
    return {'held': held, 'sales': sales, 'asked': asked, 'market_now': market_now, 'stale': stale,
            'kinds': {sku: item.get('kind') for sku, item in catalog.items() if isinstance(item, dict)}}


def problem(state, sku, kind=None):
    """The first rule this purchase would break, or None. `kind` comes from the quoted unit when there is one."""
    held, sales, now = state['held'], state['sales'], state['market_now']
    if len(held) >= STOCK_LIMIT: return 'brake_stock_full'
    recent = [s for s in sales.get(sku, []) if now-s['at'] <= RECENT*3600]
    if sku in state.get('stale', ()): return 'brake_slow_product'
    same = [u for u in held if u['sku'] == sku]
    if same:
        last = sorted(s['hold'] for s in recent[-3:])
        waited = [now-u['supplied_at'] for u in same if type(u.get('supplied_at')) in (int, float)]
        if (len(recent) < FAST_SALES or last[(len(last)-1)//2] > FAST_MINUTES*60 or len(waited) != len(same)
                or max(waited) > FAST_MINUTES*60): return 'brake_same_product_held'
    if recent and (recent[-1]['hold'] > SLOW_HOURS*3600 or recent[-1]['lost_grade']): return 'brake_slow_product'
    if not sales.get(sku):
        if any(not sales.get(u['sku']) for u in held): return 'brake_untested_in_stock'
        if (kind or state['kinds'].get(sku)) != 'food' and sku not in state['asked']: return 'brake_untested_goods_no_inquiry'
    return None


def check(root, sku, kind=None):
    """Reason text for the tool result, or None. An unreadable state stops buying: unknown stock is not 'no stock'."""
    try:
        state = load(root); reason = problem(state, sku, kind)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return REASONS['brake_state_unreadable']
    if reason == 'brake_stock_full':
        return 'Stock brake: the shop holds %d units (limit %d); sell before buying' % (len(state['held']), STOCK_LIMIT)
    return REASONS[reason] if reason else None
