"""Parent independent acceptance probes; fixtures only, no production writes."""
import json
from pathlib import Path
import checkout_closure as cc
import test_checkout_closure as f
import owner_batch as ob

out = {}
t = f.Base('runTest')
t.setUp()
try:
    u = t.unit()
    native = t.native_preview(u)
    n = ob.issue_nonce(t.con, 'L1', f.tob.CAT, f.tob.DEM, t.now)
    did = ob.record_decision(t.con, f.tob.decision('L1', n, sku=f.SKU,
        resale_credits=native['price'], proposed_purchase_qty=1), t.now)
    receipts = ob.run_batch(t.con, f.Kit(f.SKU, u), did,
        gas_reserve_credits=1, max_gas_wei=f.MAX_GAS,
        fresh_budget=lambda: dict(fresh=True, remaining_wei=ob.CAP_WEI),
        readiness=lambda *a: True, clock=f.time.time)
    wrong = t.unit(uid='u-wrong0002bb')
    result = cc.confirmed_apply(f.SKU, t.snap(wrong), root=t.root, db_path=t.dbp,
        now=f.time.time(), market_address=t.market.address)
    out['wrong_actual_unit'] = {'confirmed_unit':u['unit'], 'snapshot_unit':wrong['unit'],
        'result':result, 'required_reject':True, 'acceptance_pass':result.get('applied') is False}
finally:
    t.tearDown()
t = f.Base('runTest')
t.setUp()
try:
    u, native = t.closed_loop()
    t.approve_in_copy()
    result = cc.run_owner_oneoff(t.root, t.dbp, 'parent-no-sku', {'qty':1},
        workdir=t.tmp/'parent-tb', signer=t.signer, shop_address=t.shop.address,
        inventory_path=t.inv_file(u))
    out['caller_without_sku'] = {'result':result.get('result'),
        'required_completed':True, 'acceptance_pass':(result.get('result') or {}).get('state')=='completed'}
finally:
    t.tearDown()
print(json.dumps(out,indent=2,ensure_ascii=False))
Path(__file__).with_name('CHECKOUT_PARENT_ADVERSARIAL_RESULT.json').write_text(
    json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8')
