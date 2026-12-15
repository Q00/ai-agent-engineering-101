"""Independent fixture-only acceptance. Does not modify author source or production state."""
import hashlib
import json
import pathlib
import subprocess
import sys
import checkout_closure as cc
import test_checkout_closure as f

HERE = pathlib.Path(__file__).resolve().parent
report = {}
# Exercise original independent probe without overwriting its retained historical receipt.
target = HERE / 'CHECKOUT_PARENT_ADVERSARIAL_RESULT.json'
old = target.read_bytes()
try:
    p = subprocess.run([sys.executable, '-B', 'parent_checkout_closure_probe.py'], cwd=HERE,
                       capture_output=True, text=True)
    report['original_probe_exit'] = p.returncode
    report['original_probe'] = json.loads(target.read_text(encoding='utf-8'))
finally:
    target.write_bytes(old)
# Unit set equality must be real equality, not just membership of selected unit.
obs = {'unit':'u-confirmed', 'tx_hash':'tx-a', 'quote_id':'quote-a', 'grade':'A', 'expires_at':None}
receipt = {'u-confirmed':dict(unit='u-confirmed', tx_hash='tx-a', quote_id='quote-a', grade='A', expires_at=None, cost=1),
           'u-missing':dict(unit='u-missing', tx_hash='tx-b', quote_id='quote-b', grade='A', expires_at=None, cost=1)}
snap = {'units':[dict(unit='u-confirmed',sku=f.SKU, grade='A',expires_at=None,cost=1),
                 dict(unit='u-extra',sku=f.SKU,grade='A',expires_at=None,cost=1)]}
try:
    cc._bind_snapshot_to_receipt(f.SKU,snap,{'observed':obs},receipt)
    report['exact_receipt_unit_set'] = {'rejected':False,'required_reject':True,'snapshot_units':['u-confirmed','u-extra'],'receipt_units':['u-confirmed','u-missing']}
except cc.Refuse as e:
    report['exact_receipt_unit_set'] = {'rejected':True,'reason':str(e)}
import owner_batch as ob
import time
report['full_apply_extra_snapshot_unit'] = []
for reverse in (False, True):
    t = f.Base('runTest')
    t.setUp()
    try:
        u = t.unit()
        native = t.native_preview(u)
        nonce = ob.issue_nonce(t.con, 'L1', f.tob.CAT, f.tob.DEM, t.now)
        did = ob.record_decision(t.con, f.tob.decision('L1',nonce,sku=f.SKU,resale_credits=native['price'],proposed_purchase_qty=1),t.now)
        ob.run_batch(t.con,f.Kit(f.SKU,u),did,gas_reserve_credits=1,max_gas_wei=f.MAX_GAS,
                     fresh_budget=lambda:dict(fresh=True,remaining_wei=ob.CAP_WEI),readiness=lambda *a:True,clock=time.time)
        wrong = t.unit(uid='u-extra0002bb')
        units = [u,wrong] if not reverse else [wrong,u]
        result = cc.confirmed_apply(f.SKU,t.snap(*units),root=t.root,db_path=t.dbp,now=time.time(),market_address=t.market.address)
        report['full_apply_extra_snapshot_unit'].append({'reverse':reverse,'result':result})
    finally:
        t.tearDown()
root = cc.ROOT
before = json.loads((HERE/'CHECKOUT_FINAL_PROTECTED_BEFORE.json').read_text())
report['protected_readback'] = {rel:{'expected':h,'actual':hashlib.sha256((root/rel).read_bytes()).hexdigest(),
                                    'unchanged':h==hashlib.sha256((root/rel).read_bytes()).hexdigest()} for rel,h in before.items()}
report['source_hashes'] = {n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in ['checkout_closure.py','checkout_bridge.py','test_checkout_closure.py']}
report['live_closed'] = cc.confirmed_apply(f.SKU,{},root=root,db_path=HERE/'does-not-exist',now=0,market_address='')
(HERE/'CHECKOUT_FINAL_HERMES_ACCEPTANCE.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(report,indent=2,ensure_ascii=False))
