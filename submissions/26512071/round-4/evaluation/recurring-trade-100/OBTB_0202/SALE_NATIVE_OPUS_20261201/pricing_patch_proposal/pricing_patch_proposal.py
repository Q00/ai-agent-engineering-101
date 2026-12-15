"""PRICING PATCH PROPOSAL (source for parent deployment; NOT a current fresh price, writes no live policy).
The pinned authenticated local RPC exposes only decide/execute/status/inventory, so there is no existing read-only
pricing interface. This module is the minimal fixed-SKU addition the parent would host INSIDE the server process that
already owns the actor model (DecisionService.model): it calls the existing model.complete(messages, timeout=) with
system exactly kit.WORLD + '\\n\\n' + kit.FORMAT (same as decision_transport_launch._system), no raw-prompt RPC, no
token/ctx export. Inputs are server-owned: real 3-unit inventory, the bound cost row (adaptive_price_bounds.json),
current catalog, ALL original buyer texts with provenance. Output: a validated adaptive-price-proposal-v1 compatible
snapshot with status 'proposed_not_active' - the reader (price_reader.state) only serves status 'accepted', and this
module never writes adaptive_price_proposal.json, never extends a TTL and never resurrects proposal9692."""
import hashlib
import json
import secrets

SCHEMA = 'adaptive-price-proposal-v1'
STATUS = 'proposed_not_active'
MAX_INPUT_AGE = 300


class Reject(ValueError):
    pass


def _strict(text):
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise Reject('duplicate_key:' + k)
            d[k] = v
        return d

    def const(x):
        raise Reject('nonfinite_number')
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=const)
    except Reject:
        raise
    except (TypeError, ValueError):
        raise Reject('malformed_json')


def _num(v):
    return type(v) in (int, float) and v == v and abs(v) != float('inf')


def check_inputs(sku, inventory, bound, catalog, buyer_texts, fee, floor_price, now):
    if not (isinstance(inventory, dict) and _num(inventory.get('observed_at'))
            and 0 <= now - inventory['observed_at'] <= MAX_INPUT_AGE):
        raise Reject('inventory_stale_or_unobserved')
    units = inventory.get('units')
    if not (isinstance(units, list) and len(units) == 3 and len({u.get('unit') for u in units}) == 3):
        raise Reject('inventory_not_real3')
    mine = [u for u in units if u.get('sku') == sku]
    if len(mine) != 1 or mine[0].get('grade') not in ('A', 'B', 'C'):
        raise Reject('sku_unit_not_exactly_one')
    u = mine[0]
    if not (isinstance(bound, dict) and bound.get('unit') == u['unit'] and _num(bound.get('all_in_cost_credits'))
            and type(bound.get('ceiling_credits')) is int):
        raise Reject('bound_cost_unit_mismatch')
    if not (isinstance(catalog, dict) and _num(catalog.get('observed_at')) and 0 <= now - catalog['observed_at'] <= MAX_INPUT_AGE
            and sum(1 for i in catalog.get('items') or [] if isinstance(i, dict) and i.get('sku') == sku) == 1):
        raise Reject('catalog_stale_or_sku_not_unique')
    if not (isinstance(buyer_texts, list) and buyer_texts and all(
            isinstance(b, dict) and isinstance(b.get('text'), str) and b['text'] and isinstance(b.get('source'), str)
            and b.get('sha256') == hashlib.sha256(b['text'].encode('utf-8')).hexdigest() for b in buyer_texts)):
        raise Reject('buyer_text_provenance')
    cost = max(bound['all_in_cost_credits'], bound.get('cost_upper_bound_credits') or 0)
    floor = floor_price(cost, fee)
    if not floor <= bound['ceiling_credits']:
        raise Reject('floor_above_ceiling')
    return u, floor, bound['ceiling_credits']


def build_messages(kit, sku, unit, floor, ceiling, catalog, buyer_texts, nonce):
    user = ('OWNER PRICING (owner server; no tool use; nothing is executed from this reply).\n'
            'Propose ONE integer resale price in credits for the exact unit below. Use the system reply move with '
            'args.to equal to server_nonce and args.data exactly {"sku": "<sku>", "price": <int>}.\n'
            + json.dumps({'server_nonce': nonce, 'sku': sku, 'unit': unit['unit'], 'grade': unit['grade'],
                          'floor_credits': floor, 'ceiling_credits': ceiling}, ensure_ascii=False)
            + '\n\nCATALOG:\n' + json.dumps([i for i in catalog['items'] if i.get('sku') == sku], ensure_ascii=False)
            + '\n\nBUYER TEXTS (original, with provenance):\n'
            + json.dumps([{'source': b['source'], 'sha256': b['sha256'], 'text': b['text']} for b in buyer_texts],
                         ensure_ascii=False))
    return [{'role': 'system', 'content': kit.WORLD + '\n\n' + kit.FORMAT}, {'role': 'user', 'content': user}]


def parse_reply(text, sku, nonce, floor, ceiling):
    o = _strict(text.strip()) if isinstance(text, str) else None
    a = o.get('args') if isinstance(o, dict) else None
    if not (isinstance(a, dict) and a.get('to') == nonce and isinstance(a.get('data'), dict)):
        raise Reject('reply_not_bound_to_nonce')
    d = a['data']
    if set(d) != {'sku', 'price'} or d['sku'] != sku:
        raise Reject('reply_shape')
    if type(d['price']) is not int:                     # rejects bool, float, str
        raise Reject('price_not_int')
    if not floor <= d['price'] <= ceiling:
        raise Reject('price_out_of_bounds')
    return d['price']


def propose(model, kit, sku, inventory, bound, catalog, buyer_texts, fee, floor_price, now, timeout=120):
    u, floor, ceiling = check_inputs(sku, inventory, bound, catalog, buyer_texts, fee, floor_price, now)
    nonce = secrets.token_hex(16)
    msgs = build_messages(kit, sku, u, floor, ceiling, catalog, buyer_texts, nonce)
    raw = model.complete(msgs, timeout=timeout)
    price = parse_reply(raw, sku, nonce, floor, ceiling)
    return {'schema': SCHEMA, 'status': STATUS, 'generated_at': now,
            'prices': {sku: {'price': price, 'unit': u['unit'], 'grade': u['grade'], 'ceiling': ceiling,
                             'owned_floor': floor, 'warranty_hours': 0, 'basis': 'owner_model_proposal',
                             'basis_label': 'model_complete_proposal_not_settlement_evidence'}},
            'provenance': {'messages_sha256': hashlib.sha256(json.dumps(msgs, sort_keys=True).encode()).hexdigest(),
                           'reply_sha256': hashlib.sha256(raw.encode()).hexdigest(),
                           'buyer_text_sha256': [b['sha256'] for b in buyer_texts],
                           'inventory_observed_at': inventory['observed_at'], 'catalog_observed_at': catalog['observed_at']}}
