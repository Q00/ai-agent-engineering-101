"""Standalone read-only exact-unit acquisition-cost checker (no network, no writes, SQLite mode=ro).
Bounds are reported only as a comparison; they never contribute to the proof."""
import hashlib, json, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CREDIT_WEI = 10 ** 15


def load_sources(root=ROOT):
    db = sqlite3.connect(f"file:{(root / '.kit/demand_led_small_lot_50_v1.sqlite3').as_posix()}?mode=ro", uri=True)
    cols = [r[1] for r in db.execute('pragma table_info(intents)')]
    intents = [dict(zip(cols, r)) for r in db.execute('select * from intents')]
    outcomes = [dict(zip(['intent_id', 'status', 'tx_hash', 'recorded'], r)) for r in db.execute('select * from outcomes')]
    rd = lambda p: json.loads((root / p).read_text(encoding='utf-8'))
    return {'intents': intents, 'outcomes': outcomes,
            'supplier': rd('demand_supply_records/demand_supply_intent_Ge7c7a1f6.json'),
            'readback': rd('evaluation/demand-pilot-50-claude/PARENT_FIRST_PURCHASE_EXTERNAL_READBACK.json'),
            'bounds': rd('adaptive_price_bounds.json')}


def check(src, unit, sku, grade='C'):
    errs = []
    sup = src['supplier']
    units = [u for u in (sup.get('result') or {}).get('units') or [] if u.get('unit') == unit]
    if sup.get('state') != 'SETTLED' or sup.get('sku') != sku or len(units) != 1:
        return {'ok': False, 'errors': ['supplier_record_does_not_bind_unit']}
    u = units[0]
    cert = (u.get('cert') or {}).get('cert') or {}
    if u.get('sku') != sku or cert.get('unit') != unit or cert.get('sku') != sku or u.get('grade') != grade or cert.get('grade') != grade:
        errs.append('unit_sku_grade_mismatch')
    q, tx = sup.get('quote_id'), sup.get('tx_hash')
    its = [i for i in src['intents'] if i['quote_id'] == q and i['sku'] == sku and i['signed_hash'] == tx and i['status'] == 'signed']
    if len(its) != 1:
        return {'ok': False, 'errors': errs + ['no_unique_signed_intent_for_quote_tx']}
    it = its[0]
    if not any(o['intent_id'] == it['id'] and o['status'] == 'confirmed' and o['tx_hash'] == tx for o in src['outcomes']):
        errs.append('no_confirmed_outcome')
    if it['data_hex'] != '0x' + hashlib.sha256(q.encode()).hexdigest():
        errs.append('intent_data_not_sha256_quote')
    if int(it['value']) != int(sup['result']['total']) * CREDIT_WEI:
        errs.append('intent_value_ne_quote_total')
    rb = src['readback']; t, r = rb.get('transaction') or {}, rb.get('receipt') or {}
    if t.get('hash') != tx or r.get('transactionHash') != tx or r.get('status') != '0x1':
        errs.append('receipt_not_for_tx_or_failed')
    if t.get('input') != it['data_hex'] or int(t.get('value', '0x0'), 16) != int(it['value']) \
            or int(t.get('nonce', '0x0'), 16) != int(it['nonce']) or (t.get('to') or '').lower() != it['to_addr'].lower():
        errs.append('tx_fields_ne_intent')
    if errs:
        return {'ok': False, 'errors': errs}
    value = int(t['value'], 16)
    gas_paid = int(r['gasUsed'], 16) * int(r['effectiveGasPrice'], 16)
    gas_budget = int(it['gas']) * int(it['max_fee'])
    b = (src['bounds'].get('skus') or {}).get(sku) or {}
    return {'ok': True, 'errors': [], 'unit': unit, 'sku': sku, 'grade': grade, 'quote_id': q, 'tx_hash': tx,
            'value_wei': str(value), 'actual_gas_paid_wei': str(gas_paid), 'all_in_actual_wei': str(value + gas_paid),
            'budget_max_gas_liability_wei': str(gas_budget), 'budget_total_wei': it['total_wei'],
            'all_in_actual_credits': (value + gas_paid) / CREDIT_WEI,
            'storage_allocated': None, 'storage_status': 'unknown_not_unit_allocated',
            'bounds_comparison_only': {'bounds_unit_matches': b.get('unit') == unit,
                                       'bounds_all_in_matches': b.get('all_in_cost_credits') == (value + gas_paid) / CREDIT_WEI}}


if __name__ == '__main__':
    print(json.dumps(check(load_sources(), 'u-dd53f4c44960', 'Ge7c7a1f6'), indent=1))
