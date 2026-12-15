import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patchlib import patch

patch(Path(__file__).resolve().parent / 'staged' / 'sale_service.py', [
("""_HELD_SRC_KEYS = {""",
 """# 'stock' (owner chat 2026-12-02 "원래 있던 재고는 왜 없지"): an existing NON-held unit priced by ONE sealed official
# Market AI stock selection (per SKU, ROLLING_SALE_20261202/rolling_select.py); floor = the unit's own acquisition.
STOCK_KINDS = {'production': 'stock_market_select', 'fixture': 'FIXTURE_stock_market_select'}
STOCK_SRC_KEYS = {'kind', 'selection_nonce', 'selection_sha256', 'floor_credits', 'list_price', 'registry_price', 'consumer'}
STOCK_SELECTION_DIR = '.kit/rolling_private/sealed'
STOCK_MAX_AGE = 24 * 3600
_HELD_SRC_KEYS = {"""),
# validation: duplicate SKU allowed (distinct units, same price), stock kind
("""        if o['sku'] in skus or o['unit'] in units:
            p.append(tag + 'duplicate_sku_or_unit')
        skus.add(o['sku']); units.add(o['unit'])""",
 """        if o['unit'] in units or skus.get(o['sku'], o['price']) != o['price']:
            p.append(tag + 'duplicate_unit_or_sku_price_mismatch')      # one registry price per SKU
        skus[o['sku']] = o['price']; units.add(o['unit'])"""),
("""    skus, units = set(), set()
    for i, o in enumerate(offers):""",
 """    skus, units = {}, set()
    for i, o in enumerate(offers):"""),
("""        else:
            p.append(tag + 'kind')
    return p""",
 """        elif o['kind'] == 'stock':
            ok = (set(src) == STOCK_SRC_KEYS and src.get('kind') == STOCK_KINDS.get(mode)
                  and isinstance(src.get('selection_nonce'), str) and src['selection_nonce'].startswith('st-')
                  and _sha64(src.get('selection_sha256')) and type(src.get('floor_credits')) is int and src['floor_credits'] > 0
                  and type(src.get('list_price')) is int and src.get('registry_price') == o['price'] <= src['list_price'])
            if not ok:
                p.append(tag + 'stock_price_source_binding')
            elif not o['price'] - maroo.fees(o['price'])['shop'] > src['floor_credits']:
                p.append(tag + 'stock_price_not_above_acquisition')
        else:
            p.append(tag + 'kind')
    return p


def stock_terms(v, root, mode, now):
    \"\"\"Fresh re-verification of a stock offer against its sealed Market AI selection. Returns gate terms or Refuse.\"\"\"
    src = v.get('price_source') or {}
    if src.get('kind') != STOCK_KINDS.get(mode):
        raise sn.Refuse('stock_kind_mode_mismatch')
    try:
        raw = (Path(root) / STOCK_SELECTION_DIR / (src['selection_nonce'] + '.json')).read_bytes()
        s = json.loads(raw)
    except (OSError, ValueError, KeyError, TypeError):
        raise sn.Refuse('stock_selection_unavailable')
    f = s.get('facts') or {}
    mine = [x for x in f.get('units') or [] if isinstance(x, dict) and x.get('unit') == v['unit']]
    if not (hashlib.sha256(raw).hexdigest() == src['selection_sha256'] and s.get('outcome') == 'selected'
            and s.get('selected_price') == v['price'] and f.get('sku') == v['sku'] and len(mine) == 1
            and mine[0].get('floor_credits') <= src['floor_credits'] == f.get('floor_credits')
            and f.get('list_price') == src['list_price']):
        raise sn.Refuse('stock_selection_binding')
    if not (_num(s.get('issued_at')) and s['issued_at'] <= now < s['issued_at'] + STOCK_MAX_AGE):
        raise sn.Refuse('stock_selection_stale')
    if not now < v['not_after']:
        raise sn.Refuse('stock_offer_expired')
    return {'price': v['price'], 'floor': src['floor_credits'], 'not_after': v['not_after']}"""),
# runtime: registered terms for held + stock, multi-unit pick
("""    def _held(self, v):
        if (v.get('price_source') or {}).get('kind') in HELD_KINDS.values():
            return held_terms(v, self.root, self.mode, self.clock())
        return None""",
 """    def _held(self, v):
        k = (v.get('price_source') or {}).get('kind')
        if k in HELD_KINDS.values():
            return held_terms(v, self.root, self.mode, self.clock())
        if k in STOCK_KINDS.values():
            return stock_terms(v, self.root, self.mode, self.clock())
        return None

    def _pick(self, sku):
        \"\"\"-> (offer view, refusal). Several units of one SKU: the native issuer sells the FIRST eligible unit, so the
        offer is that unit; while it is obligated (awaiting the buyer's clearing) the next unit waits its turn.\"\"\"
        cands = [v for v in offers_of(self.activation) if v['sku'] == sku]
        if len(cands) <= 1:
            return (cands[0], None) if cands else (None, 'sku_not_activated')
        first = sn.issuer_first_unit(self.root, self._inventory(), sku, self.shop, self.clock())
        v = next((c for c in cands if c['unit'] == first), None)
        if v is None:
            return None, 'next_unit_not_offered'
        if (self.dir / ('CLAIM_%s.json' % first)).exists():
            return None, 'previous_unit_awaiting_clearing'
        return v, None"""),
("""        act = self._offer(d.get('sku'))           # v1: the activation itself; v2: the one offer of that SKU
        if act is None:
            return self._refuse('sku_not_activated')""",
 """        act, why = self._pick(d.get('sku'))       # v1: the activation itself; v2: the issuer's next unit of that SKU
        if act is None:
            return self._refuse(why)"""),
# fresh checks: stock branch (same reader/registry rule as held)
("""        if (act.get('price_source') or {}).get('kind') in HELD_KINDS.values():
            terms = held_terms(act, self.root, self.mode, self.clock())""",
 """        if (act.get('price_source') or {}).get('kind') in STOCK_KINDS.values():
            terms = stock_terms(act, self.root, self.mode, self.clock())
            pf = sn.price_facts(self.root, act['sku'], unit, act['grade'], self.clock())
            if pf['reader_mode'] != 'staging' or pf['registry_price'] != act['price']:
                raise sn.Refuse('stock_reader_or_registry_disagrees')
            fee = maroo.fees(act['price'])['shop']
            return inv, {'kind': 'stock_market_select', 'shop_fee': fee, 'cash_in': act['price'] - fee,
                         'acquisition_plus_gas_floor': terms['floor'], 'net_vs_acquisition': act['price'] - fee - terms['floor'],
                         'whole_shop_due': inv.get('storage_due_with_next_lot'),
                         'disclosure': 'price = sealed Market AI stock selection; storage not allocated per unit'}
        if (act.get('price_source') or {}).get('kind') in HELD_KINDS.values():
            terms = held_terms(act, self.root, self.mode, self.clock())"""),
])
