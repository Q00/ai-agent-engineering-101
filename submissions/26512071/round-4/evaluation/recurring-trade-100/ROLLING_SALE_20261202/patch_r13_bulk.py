"""ROLLING_SALE round 13 (owner chat 2026-12-02 "결제 1건에 여러 개" -> "예, 고쳐줘" / "네, 시작해"): bulk lots.
The Market AI's proposed_purchase_qty is bought in LOTS of up to LOT_MAX=5 units per payment (one quote
{sku, qty: n}, one signed tx, one batch_units row, one hold receipt), so the ~851-credit gas is paid once per lot.
Buyer (owner_batch.run_batch + native_transport): every unit of the lot passes the SAME reject-only quote gate on its
per-unit share (ceil(total/n), ceil(gas reserve/n)) and the certificate checks; confirm requires every lot unit in the
inventory; the receipt facts carry lot = {n, units[]} (facts.unit == units[0], so the single-unit path is unchanged).
Seller (sale_service.held_terms, rolling.held_offers, rolling_select.held_units/held_floor): each lot unit is a held
unit whose floor = its own inventory goods cost + ceil(actual gas / n). A malformed lot prices nothing (fail closed;
hold_maintenance.held_state still sees every lot unit as held via the facts text, so it can never be sold as stock).
Stage-2 prompt tells the Market AI about lots. All ledger triggers unchanged. Patches STAGED copies only."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
SALE = D / 'SALE_NATIVE_OPUS_20261201'
PRE = {D / 'native_transport.py': '2d2cad7d2c01a9ec', D / 'owner_batch.py': '3d49ac86c444c4b6',
       D / 'decision_transport_launch.py': '08bfcf84a125d1db', SALE / 'sale_service.py': 'b40c5f842fe58281',
       HERE / 'rolling.py': '0af2b7c80ed83d2c', HERE / 'rolling_select.py': '4078cc7a62aec4d9'}
for p, h in PRE.items():
    assert hashlib.sha256(p.read_bytes()).hexdigest().startswith(h), p
(HERE / 'preserved_r12').mkdir(exist_ok=True)
for p in PRE:
    shutil.copyfile(p, HERE / 'preserved_r12' / p.name)
    shutil.copyfile(p, HERE / 'staged' / p.name)
S = {p.name: HERE / 'staged' / p.name for p in PRE}

LOT_HELPER = '''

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
'''

# ---------------------------------------------------------------- native_transport
patch(S['native_transport.py'], [
("""BATCH_TOOL = 'owner_batch_oneoff'""", """LOT_MAX = 5                                # r13 (owner chat "예, 고쳐줘"): units per payment (one quote/tx)
BATCH_TOOL = 'owner_batch_oneoff'"""),
("""    def quote(self, sku):
        c = self._credit_wei()
        r = self.http.post(self.k.market + '/api/supply', json={'sku': sku, 'qty': 1}, headers=self._headers())
""", """    def quote(self, sku, qty=1):
        if type(qty) is not int or not 1 <= qty <= LOT_MAX:
            raise TransportHalt('lot_qty_invalid')
        c = self._credit_wei()
        r = self.http.post(self.k.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=self._headers())
"""),
("""            u = b['units'][0]
            if not isinstance(u, dict) or u.get('sku') != sku:
                raise TransportHalt('fee_mismatch')
""", """            us = b['units']
            if not (isinstance(us, list) and len(us) == qty and all(isinstance(x, dict) and x.get('sku') == sku
                                                                    and isinstance(x.get('unit'), str) for x in us)
                    and len({x['unit'] for x in us}) == qty):
                raise TransportHalt('fee_mismatch')
            u = us[0]
"""),
("""        return dict(qid=qid, total=total, deadline=deadline, unit=dict(u), pay=dict(to=to, wei=wei, data=data),""",
 """        return dict(qid=qid, total=total, deadline=deadline, unit=dict(u), pay=dict(to=to, wei=wei, data=data),
                    units=[dict(x) for x in us], qty=qty,                       # r13: every unit of the lot"""),
("""        want = q['unit'].get('unit')
        hit = [x for x in units if isinstance(x, dict) and x.get('unit') == want and x.get('sku') == q['unit']['sku']]
        if len(hit) != 1:
            raise TransportHalt('inventory_not_reflected')
        x = hit[0]
        return dict(qid=q['qid'], unit=x.get('unit'), sku=x.get('sku'), grade=x.get('grade'),
                    expires_at=x.get('expires_at'), cost=q['total'], confirm_body=body, inventory_unit=x)
""", """        members = q.get('units') or [q['unit']]
        hits = []
        for m in members:                                                   # r13: every lot unit must be reflected
            hit = [x for x in units if isinstance(x, dict) and x.get('unit') == m.get('unit') and x.get('sku') == m.get('sku')]
            if len(hit) != 1:
                raise TransportHalt('inventory_not_reflected')
            hits.append(hit[0])
        x = hits[0]
        out = dict(qid=q['qid'], unit=x.get('unit'), sku=x.get('sku'), grade=x.get('grade'),
                   expires_at=x.get('expires_at'), cost=q['total'], confirm_body=body, inventory_unit=x)
        if len(hits) > 1:
            out['lot'] = {'n': len(hits), 'units': [h.get('unit') for h in hits]}
            out['inventory_units'] = hits
        return out
"""),
])

# ---------------------------------------------------------------- owner_batch
patch(S['owner_batch.py'], [
("""LIFETIME_WEI = 200 * 10**18
""", """LIFETIME_WEI = 200 * 10**18
# ROLLING_SALE r13 (owner chat "예, 고쳐줘"): a native hold decision's units are bought in lots of up to LOT_MAX per
# payment (one quote / tx / batch_units row / hold receipt). Fixture or sell-ready paths keep one unit per payment.
LOT_MAX = 5


def lot_plan(qty, lots):
    \"\"\"r13: payment sizes for qty units: [5, 5, 2] for 12 when lots are enabled, else [1] * qty.\"\"\"
    if not lots:
        return [1] * qty
    return [LOT_MAX] * (qty // LOT_MAX) + ([qty % LOT_MAX] if qty % LOT_MAX else [])
"""),
("""    done = con.execute('select count(*) from batch_units where decision_id = ?', (decision_id,)).fetchone()[0]
    receipts = []
    for idx in range(done + 1, d['proposed_purchase_qty'] + 1):
""", """    done = con.execute('select count(*) from batch_units where decision_id = ?', (decision_id,)).fetchone()[0]
    receipts = []
    sizes = lot_plan(d['proposed_purchase_qty'], native and hold)           # r13: one payment per lot
    for idx in range(done + 1, len(sizes) + 1):
        n = sizes[idx - 1]
"""),
("""        try:
            q = kit.quote(d['sku'])
        except Exception as e:
            raise Halt(f'quote_refused:{e}')
""", """        try:
            q = kit.quote(d['sku'], n) if n > 1 else kit.quote(d['sku'])
        except Exception as e:
            raise Halt(f'quote_refused:{e}')
        members = q.get('units') if n > 1 else [q.get('unit')]
        if not (isinstance(members, list) and len(members) == n and members[0] == q.get('unit')):
            raise Halt('lot_quote_units_mismatch')
"""),
("""        gate = qg.quote_gate(dm, q.get('unit'), gate_total, q.get('qid'), q.get('deadline'), gas_reserve_credits,
                             now=clock())
        if gate:
            raise Halt(f'quote_gate:{gate}')
""", """        gate = None                                  # r13: every lot unit on its per-unit share (n == 1: unchanged)
        for m in members:
            gate = gate or qg.quote_gate(dm, m, -(-gate_total // n) if type(gate_total) is int else gate_total,
                                         q.get('qid'), q.get('deadline'), -(-gas_reserve_credits // n), now=clock())
        if gate:
            raise Halt(f'quote_gate:{gate}')
"""),
("""        if hold and q.get('unit', {}).get('cert') is not None:
            cp = hold_cert_problem(q.get('unit'), d['sku'], adm['kind'], mkt)
            if cp:
                raise Halt(f'hold_quote_certificate:{cp}')               # before admission => zero intent/pay
""", """        for m in members if hold else []:
            if m.get('cert') is not None:
                cp = hold_cert_problem(m, d['sku'], adm['kind'], mkt)
                if cp:
                    raise Halt(f'hold_quote_certificate:{cp}')           # before admission => zero intent/pay
"""),
("""        if hold and actual_ok:
            inv = facts.get('inventory_unit')
            confirmed_now = clock()
            exp = facts.get('expires_at')
            life_known = type(exp) in (int, float) and math.isfinite(exp)
            actual_ok = (isinstance(inv, dict)
                         and (u.get('cert') is None or inv.get('cert') == u['cert'])
                         and hold_cert_problem(inv, d['sku'], adm['kind'], mkt) is None
                         and (adm['kind'] != 'food' or (life_known and exp > confirmed_now))
                         and (c['min_life_s'] is None or
                              (life_known and exp - confirmed_now >= c['min_life_s'])))
""", """        if actual_ok and n > 1:                      # r13: the whole lot, in quote order, exactly
            invs = facts.get('inventory_units')
            actual_ok = (facts.get('lot') == {'n': n, 'units': [m['unit'] for m in members]}
                         and isinstance(invs, list) and len(invs) == n and invs[0] == facts.get('inventory_unit')
                         and all(isinstance(i, dict) and i.get('unit') == m['unit'] and i.get('sku') == d['sku']
                                 and i.get('grade') == m.get('grade') and i.get('expires_at') == m.get('expires_at')
                                 for i, m in zip(invs, members)))
        if hold and actual_ok:
            confirmed_now = clock()
            for inv, m in zip(facts.get('inventory_units') if n > 1 else [facts.get('inventory_unit')], members):
                exp = inv.get('expires_at') if isinstance(inv, dict) else None
                life_known = type(exp) in (int, float) and math.isfinite(exp)
                actual_ok = actual_ok and (isinstance(inv, dict)
                             and (m.get('cert') is None or inv.get('cert') == m['cert'])
                             and hold_cert_problem(inv, d['sku'], adm['kind'], mkt) is None
                             and (adm['kind'] != 'food' or (life_known and exp > confirmed_now))
                             and (c['min_life_s'] is None or
                                  (life_known and exp - confirmed_now >= c['min_life_s'])))
"""),
])

# ---------------------------------------------------------------- decision prompt (Market AI)
patch(S['decision_transport_launch.py'], [
("""            + json.dumps(decision_skeleton(snap, nonce), ensure_ascii=False)
            + '\\n\\nFACTS:\\n' + facts
""", """            + json.dumps(decision_skeleton(snap, nonce), ensure_ascii=False)
            + '\\n\\nOWNER LOT POLICY: each payment costs ~851 credits of gas. proposed_purchase_qty units are bought in '
            'lots of up to 5 units per payment, so gas per unit is ~851 / lot size. You may stock several units of an '
            'item with real, repeated demand; every unit must still clear its own share of cost and fees.'
            + '\\n\\nFACTS:\\n' + facts
"""),
])

# ---------------------------------------------------------------- seller: sale_service.held_terms
patch(S['sale_service.py'], [
("""def offer_name(v):
""", LOT_HELPER.lstrip('\n') + """

def offer_name(v):
"""),
("""    gas = actual_gas_credits(root, signed, tx[0], tx[1])              # r11: actual receipt fee when verified
    if not (unit_id == src['unit_id'] and rsku == dsku == v['sku'] and status == 'signed' and signed
            and facts.get('unit') == v['unit'] and facts.get('sku') == v['sku']
""", """    members = lot_units(facts)                                        # r13: units of this receipt's one tx
    gas = gas_share(actual_gas_credits(root, signed, tx[0], tx[1]), len(members))   # r11 actual fee, r13 split
    if not (unit_id == src['unit_id'] and rsku == dsku == v['sku'] and status == 'signed' and signed
            and v['unit'] in members and facts.get('sku') == v['sku']
"""),
])

# ---------------------------------------------------------------- seller: rolling.held_offers
patch(S['rolling.py'], [
("""def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):
""", LOT_HELPER.lstrip('\n') + """

def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):
"""),
("""    for rid, uid, sku, facts, credits, decision, raw_sha, value, total, signed_hash in rows:
        facts, decision = json.loads(facts), json.loads(decision)
        unit = facts.get('unit')
        same = [u for u in units if u.get('sku') == sku]
""", """    for rid, uid, sku, facts, credits, decision, raw_sha, value, total, signed_hash, unit, n in (
            r[:3] + (json.loads(r[3]),) + r[4:] + (m, len(lot_units(json.loads(r[3]))))
            for r in rows for m in lot_units(json.loads(r[3]))):              # r13: every unit of a lot receipt
        decision = json.loads(decision)
        same = [u for u in units if u.get('sku') == sku]
"""),
("""        gas = actual_gas_credits(root, signed_hash, value, total)      # r11: actual receipt fee when verified
        goods = u.get('cost')""", """        gas = gas_share(actual_gas_credits(root, signed_hash, value, total), n)   # r11 actual fee, r13 lot split
        goods = u.get('cost')"""),
])

# ---------------------------------------------------------------- seller: rolling_select
patch(S['rolling_select.py'], [
("""        return {json.loads(f).get('unit') for (f,) in con.execute('select facts from batch_hold_receipts')}
""", """        return {m for (f,) in con.execute('select facts from batch_hold_receipts') for m in lot_units(json.loads(f))}
"""),
("""def held_floor(root, u):
""", LOT_HELPER.lstrip('\n') + """

def held_floor(root, u):
"""),
("""    m = [(int(v), int(t), h) for f, v, t, h in rows if json.loads(f).get('unit') == u['unit']]
    if len(m) != 1 or type(u.get('cost')) is not int or u['cost'] <= 0:
        raise ValueError('held_floor_unknown')
    gas = actual_gas_credits(root, m[0][2], m[0][0], m[0][1])           # r11: actual receipt fee when verified
""", """    m = [(int(v), int(t), h, len(lot_units(json.loads(f)))) for f, v, t, h in rows if u['unit'] in lot_units(json.loads(f))]
    if len(m) != 1 or type(u.get('cost')) is not int or u['cost'] <= 0:
        raise ValueError('held_floor_unknown')
    gas = gas_share(actual_gas_credits(root, m[0][2], m[0][0], m[0][1]), m[0][3])   # r11 actual fee, r13 lot split
"""),
])
for n, p in S.items():
    print(n, hashlib.sha256(p.read_bytes()).hexdigest()[:16])
