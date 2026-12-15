"""ROLLING_SALE_20261202 (owner chat 2026-12-02 "판매 코드 수정해라"): offer builder for the Parent v2 sale activation.

held offers  : every confirmed batch_hold_receipts unit that is still the ONLY unit of its SKU in the fresh inventory,
               unclaimed, (food) at least FOOD_MIN_LIFE_S from expiry. Price = the official Market AI resale decision
               recorded at purchase (batch_decisions.decision.resale_credits; sealed capture sha bound). Floor = the
               unit's ledger acquisition credits + signed gas bound; an offer whose cash-in does not exceed it is
               skipped (never repriced by code).
clearance    : the owner-mandate Kleenex offer with the sealed Market AI selection (only while the mandate runs).
documents    : Parent registry entries (price_credits = offer price; journal ids kept or newly created) and empty
               demand-checkout journals for SKUs that never had one. Nothing else is touched.
"""
import hashlib, json, os, secrets, sqlite3, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DB_REL = '.kit/recurring_trade_100_v1.sqlite3'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
TOOL_LOGIC = 'tools/generic_sku_checkout/logic.py'
JOURNAL_SCHEMA = 'demand-checkout-journal-v1'
FOOD_MIN_LIFE_S = 6 * 3600
ENTRY_KEYS = {'tool', 'logic_sha256', 'price_credits', 'journal_id', 'kind'}


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _fee(price):
    import maroo
    return maroo.fees(price)['shop']


GAS_RECEIPTS = '.kit/rolling_private/gas_receipts.json'


def actual_gas_credits(root, signed_hash, value_wei, total_wei):
    """r11 (owner chat "실제 가스비로"): gas actually paid (official receipt) in credits, else the signed reservation."""
    reserved_wei = int(total_wei) - int(value_wei)
    reserved = -(-reserved_wei // (10 ** 15))
    try:
        rec = json.loads((Path(root) / GAS_RECEIPTS).read_text(encoding='utf-8'))[str(signed_hash).lower()]
        fee, used, price = rec['fee_wei'], rec['gas_used'], rec['effective_gas_price']
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return reserved
    if (type(fee) is int and type(used) is int and type(price) is int and rec.get('status') == 1
            and fee == used * price and 0 < fee <= reserved_wei):
        return -(-fee // (10 ** 15))
    return reserved


def lot_units(facts):
    """r13 bulk: inventory unit ids of ONE held receipt (one tx). [facts.unit] for a single-unit receipt; [] for a
    malformed lot (fail closed: nothing is priced from it)."""
    if not isinstance(facts, dict):
        return []
    lot = facts.get('lot')
    if lot is None:
        return [facts.get('unit')]
    us = lot.get('units') if isinstance(lot, dict) else None
    if (isinstance(us, list) and type(lot.get('n')) is int and lot['n'] == len(us) >= 2 and len(set(us)) == len(us)
            and all(isinstance(x, str) and x for x in us) and us[0] == facts.get('unit')):
        return list(us)
    return []


def gas_share(gas, n):
    """r13: a lot's one tx gas, split over its n units (ceil, so the n shares never undercount the real fee)."""
    return -(-int(gas) // max(1, int(n)))


# r22 owner clearance (owner chat 2026-12-03 "2안 상품값까지 할인"): floor = goods cost only (gas waived) for these SKUs.
OWNER_CLEARANCE_SKUS = ('G02a83f63', 'G9cb0dff4', 'G0026722f')
OWNER_CLEARANCE_UNTIL = 1796526847


def owner_goods_floor(sku, now=None):
    return sku in OWNER_CLEARANCE_SKUS and (time.time() if now is None else now) < OWNER_CLEARANCE_UNTIL


def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):
    """-> (offers, skipped{unit: reason}). inv = fresh authenticated inventory dict; names = {sku: catalog name}.
    selections (r5, owner chat "Yes, reprice") = {sku: (sealed held-mode selection, sha)}: a held unit listed in a
    usable selection is offered at the selected price (receipt binding unchanged); otherwise at the purchase decision."""
    units = [u for u in (inv or {}).get('units') or [] if isinstance(u, dict)]
    con = sqlite3.connect((Path(root) / DB_REL).as_uri() + '?mode=ro', uri=True)
    try:
        if not con.execute("select 1 from sqlite_master where type='table' and name='batch_hold_receipts'").fetchone():
            return [], {}
        rows = con.execute(
            "select r.id, r.unit_id, r.sku, r.facts, u.credits, d.decision, d.raw_sha256, t.value, t.total_wei, t.signed_hash "
            "from batch_hold_receipts r join batch_units u on u.id = r.unit_id "
            "join batch_decisions d on d.id = r.decision_id "
            "join batch_tx_intents t on t.unit_id = r.unit_id and t.status = 'signed' "
            "join batch_outcomes o on o.intent_id = r.unit_id and o.status = 'confirmed' order by r.id").fetchall()
    finally:
        con.close()
    offers, skipped = [], {}
    for rid, uid, sku, facts, credits, decision, raw_sha, value, total, signed_hash, unit, n in (
            r[:3] + (json.loads(r[3]),) + r[4:] + (m, len(lot_units(json.loads(r[3]))))
            for r in rows for m in lot_units(json.loads(r[3]))):              # r13: every unit of a lot receipt
        decision = json.loads(decision)
        same = [u for u in units if u.get('sku') == sku]
        if not any(u.get('unit') == unit for u in same):
            skipped[unit] = 'not_in_inventory'; continue
        u = next(x for x in same if x.get('unit') == unit)              # several units per SKU: sold in issuer order
        if (Path(state_dir) / ('CLAIM_%s.json' % unit)).exists():
            skipped[unit] = 'claimed'; continue
        if u.get('grade') not in ('A', 'B', 'C'):
            skipped[unit] = 'grade_unknown'; continue
        if u.get('kind') == 'food' and not (isinstance(u.get('expires_at'), (int, float)) and u['expires_at'] - now >= FOOD_MIN_LIFE_S):
            skipped[unit] = 'food_life_short'; continue
        price = decision.get('resale_credits')
        gas = gas_share(actual_gas_credits(root, signed_hash, value, total), n)   # r11 actual fee, r13 lot split
        goods = u.get('cost')                                     # storage backlog paid with the lot is sunk
        if type(goods) is not int or not 0 < goods <= int(credits):
            skipped[unit] = 'goods_cost_unknown'; continue
        goods = max(goods, -(-int(credits) // max(1, n)))         # r43 owner "매입가로 바꿔": floor = paid unit price
        floor = goods if owner_goods_floor(sku, now) else goods + gas      # r22 owner clearance: gas waived
        resel = None
        sel = (selections or {}).get(sku)
        if sel:
            s, ssha = sel
            mine = [x for x in s['facts'].get('units') or [] if x.get('unit') == unit]
            sp = s.get('selected_price')
            if s['facts'].get('unit_mode') == 'held' and len(mine) == 1 and mine[0].get('floor_credits') == floor \
                    and type(sp) is int and sp <= s['facts'].get('list_price', 0) and sp - _fee(sp) > floor:
                resel = {'selection_nonce': s['nonce'], 'selection_sha256': ssha}
                sale_price = sp
        if resel is None:
            sale_price = price
        if type(sale_price) is not int or not sale_price - _fee(sale_price) > floor:
            skipped[unit] = 'resale_not_above_acquisition'; continue
        src = {'kind': held_kind, 'receipt_id': rid, 'unit_id': uid, 'decision_raw_sha256': raw_sha, 'resale_credits': price,
               'acquisition_credits': int(credits), 'goods_credits': goods, 'gas_credits': gas, 'floor_credits': floor,
               'registry_price': sale_price, 'consumer': 'price_reader.price_for (original, STAGING -> Parent registry)'}
        src.update(resel or {})
        offers.append({'kind': 'held', 'sku': sku, 'unit': unit, 'grade': u['grade'], 'price': sale_price,
                       'name': str(names.get(sku) or u.get('name') or sku)[:80], 'price_source': src})
    return offers, skipped


def clearance_offer(sel, sel_sha, mandate, mandate_sha, mandate_path, kind, name):
    price = sel['selected_price']
    return {'kind': 'clearance', 'sku': mandate['sku'], 'unit': mandate['unit'], 'grade': mandate['grade'], 'price': price,
            'name': name, 'price_source': {'kind': kind, 'mandate_path': str(mandate_path), 'mandate_sha256': mandate_sha,
            'floor': mandate['min_price_credits'], 'mandate_expires_at': mandate['expires_at'], 'selection_sha256': sel_sha,
            'selection_nonce': sel['nonce'], 'registry_price': price,
            'consumer': 'price_reader.price_for (original, STAGING -> Parent registry)'}}


def journal_id_of(root, sku):
    p = Path(root) / 'demand_checkout_records' / (sku + '.json')
    if not p.is_file():
        return None
    j = json.loads(p.read_text(encoding='utf-8'))
    return j.get('journal_id') if j.get('schema') == JOURNAL_SCHEMA and j.get('sku') == sku else 'INVALID'


def documents(root, offers, kinds):
    """-> (new_registry_dict, journals_to_create{sku: doc}). kinds = {sku: 'goods'|'food'} from the fresh inventory."""
    reg = json.loads((Path(root) / REGISTRY).read_text(encoding='utf-8'))
    cr = reg['checkout_registry']
    logic = sha_file(Path(root) / TOOL_LOGIC)
    create = {}
    for o in offers:
        sku, e = o['sku'], cr.get(o['sku'])
        jid = journal_id_of(root, sku)
        if jid == 'INVALID':
            raise ValueError('journal_invalid:' + sku)
        if isinstance(e, dict):
            if set(e) != ENTRY_KEYS or e['tool'] != 'generic_sku_checkout' or e['logic_sha256'] != logic:
                raise ValueError('registry_entry_invalid:' + sku)
            if jid is None:
                create[sku] = {'schema': JOURNAL_SCHEMA, 'sku': sku, 'journal_id': e['journal_id'], 'reservations': {}}
            elif jid != e['journal_id']:
                raise ValueError('registry_journal_mismatch:' + sku)
            e['price_credits'] = o['price']
        else:
            if jid is None:
                jid = 'roll-' + secrets.token_hex(8)
                create[sku] = {'schema': JOURNAL_SCHEMA, 'sku': sku, 'journal_id': jid, 'reservations': {}}
            cr[sku] = {'tool': 'generic_sku_checkout', 'logic_sha256': logic, 'price_credits': o['price'],
                       'journal_id': jid, 'kind': kinds[sku]}
    return reg, create


def write_journal(root, doc):
    p = Path(root) / 'demand_checkout_records' / (doc['sku'] + '.json')
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0))
    try:
        os.write(fd, json.dumps(doc).encode('utf-8')); os.fsync(fd)
    finally:
        os.close(fd)


def build_v2(ss, root, offers, ctx, generation, key, now, ttl=6 * 3600):
    a = {'schema': ss.SCHEMA_V2, 'activation_id': 'roll-' + secrets.token_hex(12), 'shop_url': ctx['shop_url'],
         'created_at': now, 'not_after': now + min(ttl, ss.ROLLING_MAX_TTL), 'offers': offers,
         'bind': ss.binding(root, ctx['wallet'], ctx['shop_url'], ctx['market'], generation)}
    return ss.sign_authority(a, key)


def stock_offers(root, inv, selections, now, state_dir, stock_kind, names, held):
    """selections = {sku: (sealed selection dict, sha)} -> (offers, skipped). Every selected NON-held unit of the SKU
    still in inventory, unclaimed and (food) not near expiry, at the ONE selected price of that SKU."""
    units = {u.get('unit'): u for u in (inv or {}).get('units') or [] if isinstance(u, dict)}
    offers, skipped = [], {}
    for sku, (sel, ssha) in sorted(selections.items()):
        f, price = sel['facts'], sel['selected_price']
        for fu in f['units']:
            unit, u = fu['unit'], units.get(fu['unit'])
            if u is None or u.get('sku') != sku:
                skipped[unit] = 'not_in_inventory'; continue
            if unit in held:
                skipped[unit] = 'held_unit'; continue
            if (Path(state_dir) / ('CLAIM_%s.json' % unit)).exists():
                skipped[unit] = 'claimed'; continue
            if u.get('grade') not in ('A', 'B', 'C'):
                skipped[unit] = 'grade_unknown'; continue
            if u.get('kind') == 'food' and not (isinstance(u.get('expires_at'), (int, float)) and u['expires_at'] - now >= FOOD_MIN_LIFE_S):
                skipped[unit] = 'food_life_short'; continue
            if not price - _fee(price) > f['floor_credits']:
                skipped[unit] = 'price_not_above_acquisition'; continue
            offers.append({'kind': 'stock', 'sku': sku, 'unit': unit, 'grade': u['grade'], 'price': price,
                           'name': str(names.get(sku) or u.get('name') or sku)[:80],
                           'price_source': {'kind': stock_kind, 'selection_nonce': sel['nonce'], 'selection_sha256': ssha,
                                            'floor_credits': f['floor_credits'], 'list_price': f['list_price'],
                                            'registry_price': price,
                                            'consumer': 'price_reader.price_for (original, STAGING -> Parent registry)'}})
    return offers, skipped


def harmonize(offers, inv, first_unit):
    """One registry price per SKU: keep the offers of each SKU whose price equals the price of the unit the native
    issuer sells next (first_unit(sku) -> unit or None). -> (kept, dropped{unit: reason})."""
    by = {}
    for o in offers:
        by.setdefault(o['sku'], []).append(o)
    kept, dropped = [], {}
    for sku, os_ in by.items():
        if len({o['price'] for o in os_}) == 1:
            kept += os_; continue
        f = first_unit(sku)
        lead = next((o for o in os_ if o['unit'] == f), None)
        for o in os_:
            if lead is not None and o['price'] == lead['price']:
                kept.append(o)
            else:
                dropped[o['unit']] = 'sku_price_differs_from_next_unit'
    return kept, dropped
