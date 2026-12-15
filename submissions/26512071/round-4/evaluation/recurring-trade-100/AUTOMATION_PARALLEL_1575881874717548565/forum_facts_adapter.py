"""STAGE-ONLY read-only forum facts adapter (NOT installed; frozen-v1-source.py is never rewritten).
Strict (final correction): unit kind food|goods must equal the catalog kind; food needs a finite expiry (None is
invalid); grade A|B|C only; a duplicate catalog SKU (even with zero units) makes complete=False. Facts only:
nothing here is checkout/reservation proof.

Legacy frozen-v1-source.py:66 `if len(us)!=1 or len(cs)!=1: raise ValueError('unit/catalog mismatch')` pins ONE unit
(u-e5500db82f4b / G02f9f99c / expires 1795761495): when that unit is sold, missing or expired the whole facts block
becomes {'unavailable': ...} even though other SKUs are valid. This adapter takes CAPTURED inventory/catalog + a
trusted `now` (no HTTP, no token) and reports facts per actual unit.sku join:
- valid other SKUs are never dropped; zero stock is a normal per-SKU fact, not an error;
- expired units are never promotional; ambiguous duplicate unit ids / catalog SKUs fail closed PER UNIT with
  diagnostics, and `complete` is then False (never claimed fully valid);
- stock is not checkout eligibility or a reservation: `checkout_eligible` is always None (unknown) and held/reserved
  units are reported as held, never promotional.
"""
import math
import re

SCHEMA = 'forum-facts-adapter-v1'
LEGACY_TARGET = dict(unit='u-e5500db82f4b', sku='G02f9f99c', expires_at=1795761495)
_HOLD_KEYS = ('held', 'reserved', 'reservation', 'hold')
GRADES = ('A', 'B', 'C')
KINDS = ('food', 'goods')


def _num(x):
    return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x)


def facts_adapter(inventory, catalog, now, target=LEGACY_TARGET):
    if not _num(now):
        raise ValueError('trusted now required')
    units = inventory.get('units') if isinstance(inventory, dict) else None
    if not isinstance(units, list) or not isinstance(catalog, list):
        return dict(schema=SCHEMA, status='unavailable', reason='bad_capture', units=[], skus={}, complete=False)
    diag = []
    cat = {}
    for row in catalog:
        if isinstance(row, dict) and isinstance(row.get('sku'), str):
            cat.setdefault(row['sku'], []).append(row)
        else:
            diag.append('catalog_row_malformed')
    for sku, rows in cat.items():
        if len(rows) > 1:
            diag.append(f'ambiguous_catalog_sku:{sku}')      # even with zero units -> complete False
    unit_ids = {}
    for u in units:
        if isinstance(u, dict) and isinstance(u.get('unit'), str):
            unit_ids[u['unit']] = unit_ids.get(u['unit'], 0) + 1
    out = []
    for u in units:
        if not isinstance(u, dict) or not isinstance(u.get('unit'), str) or not isinstance(u.get('sku'), str):
            diag.append('unit_row_malformed')
            continue
        f = dict(unit=u['unit'], sku=u['sku'], status=None, promotional=False, held=False, checkout_eligible=None, facts_only=True,
                 reasons=[])
        rows = cat.get(u['sku'], [])
        if unit_ids[u['unit']] != 1:
            f['reasons'].append('ambiguous_duplicate_unit')
        if len(rows) > 1:
            f['reasons'].append('ambiguous_duplicate_sku')
        if not rows:
            f['reasons'].append('catalog_missing')
        if any(u.get(k) for k in _HOLD_KEYS):
            f['held'] = True
        exp, grade = u.get('expires_at'), u.get('grade')
        if exp is not None and not _num(exp):
            f['reasons'].append('expiry_invalid')
        if u.get('kind') not in KINDS:
            f['reasons'].append('unit_kind_invalid')
        if u.get('kind') == 'food' and not _num(exp):
            f['reasons'].append('expiry_required_food')
        if not isinstance(grade, str) or grade not in GRADES:
            f['reasons'].append('grade_invalid')
        if len(rows) == 1:
            c = rows[0]
            if type(c.get('list_price')) is not int or c['list_price'] <= 0:
                f['reasons'].append('price_invalid')
            if not isinstance(c.get('name'), str) or not c['name']:
                f['reasons'].append('name_invalid')
            if c.get('kind') not in KINDS or c.get('kind') != u.get('kind'):
                f['reasons'].append('kind_mismatch')
            if not f['reasons']:
                f.update(name=c['name'], price=c['list_price'], grade=grade, expires_at=exp, kind=u.get('kind'))
        if f['reasons'] and any(r.startswith('ambiguous') for r in f['reasons']):
            f['status'] = 'ambiguous'
        elif f['reasons']:
            f['status'] = 'invalid'
        elif _num(exp) and exp <= now:
            f['status'] = 'expired'
        elif f['held']:
            f['status'] = 'held'
        else:
            f['status'] = 'valid'
            f['promotional'] = True
        out.append(f)
    skus = {}
    for sku, rows in cat.items():
        mine = [f for f in out if f['sku'] == sku]
        skus[sku] = dict(stock_units=len(mine), valid_units=sum(f['status'] == 'valid' for f in mine),
                         zero_stock=not mine, ambiguous_catalog=len(rows) > 1, checkout_eligible=None)
    tgt = None
    if target:
        hits = [f for f in out if f['unit'] == target['unit']]
        tgt = dict(target, status='missing' if not hits else ('ambiguous' if len(hits) > 1 else hits[0]['status']))
    bad = [f for f in out if f['status'] in ('ambiguous', 'invalid')] or diag
    valid = [f for f in out if f['status'] == 'valid']
    status = 'complete' if not bad else ('partial' if valid else 'unavailable')
    return dict(schema=SCHEMA, status=status, complete=not bad, partial=bool(bad) and bool(valid), units=out,
                promotional_units=[f['unit'] for f in valid], skus=skus, legacy_target=tgt,
                diagnostics=sorted(set(diag)), stock_is_reservation_proof=False, now=now)
