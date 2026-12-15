"""Offline suite + saved authentic public evidence replay; unique receipts only.
No provider calls, keys, registration, spending, live-process control or tools edits.
"""
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SOURCES=ROOT/'evaluation/transaction-evidence-sources'
sys.path.insert(0,str(HERE))
from chain_evidence import normalize_rpc, verify_chain
from transaction_evidence import initialize, observe_unknown
from transaction_context import build_context


def main():
    run=ROOT/'evaluation/transaction-evidence-runs'/('OFFLINE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir(parents=True)
    env=os.environ.copy()
    if os.name=='nt':
        scratch=Path.home()/'AppData/Local/hermes/cache/scratch'
        scratch.mkdir(parents=True,exist_ok=True)
        env.update({'TEMP':str(scratch),'TMP':str(scratch),'TMPDIR':str(scratch)})
    checks=[]
    for name,pattern in [('focused','test_transaction_evidence.py'),('all-strategy','test*.py')]:
        cmd=[sys.executable,'-m','unittest','discover','-s',str(HERE),'-p',pattern,'-v']
        result=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True)
        (run/(name+'.stdout')).write_bytes(result.stdout)
        (run/(name+'.stderr')).write_bytes(result.stderr)
        checks.append({'name':name,'command':cmd,'returncode':result.returncode,'status':'PASS' if result.returncode==0 else 'FAIL'})
    rpc=SOURCES/'rpc-with-useragent'
    def rpc_result(name):return json.loads((rpc/('rpc-'+name+'.raw')).read_bytes())['result']
    captured=json.loads((rpc/'public-chain-readback.json').read_bytes())
    observed=int(datetime.datetime.fromisoformat(captured['observed_at']).timestamp())
    proof=normalize_rpc(transaction=rpc_result('eth_getTransactionByHash'),receipt=rpc_result('eth_getTransactionReceipt'),
          canonical_block=json.loads((rpc/'rpc-canonical-height.raw').read_bytes())['result'],
          finalized_block=rpc_result('eth_getBlockByNumber'),head=rpc_result('eth_blockNumber'),
          chain_id=rpc_result('eth_chainId'),observed_at=observed,rpc_source=captured['rpc'])
    row=next(r for r in json.loads((SOURCES/'public-ledger-tail.raw').read_bytes()) if r['seq']==202)
    joins=json.loads((SOURCES/'public-identity-bindings.json').read_bytes())['matching_public_joins']
    buyer=next(r['data']['pubkey'] for r in joins if r['data']['role']=='buyer')
    seller=next(r['data']['pubkey'] for r in joins if r['data']['role']=='shop')
    card=json.loads((SOURCES/'chain-card.raw').read_bytes())
    checkout=row['data']['checkout_hash']
    anchor=base64.urlsafe_b64decode(checkout+'='*((4-len(checkout)%4)%4)).hex()
    expected={'chain_id':card['chain_id'],'signer':buyer,'to':seller,
              'value_wei':(row['data']['amount']-row['data']['shop_fee'])*card['credit_wei'],
              'data':'0x'+anchor,'contract_hash':None,'checkout_hash_hex':anchor,
              'minimum_confirmations':2,'trusted_rpc_source':captured['rpc'],'as_of':observed,'max_age':10}
    verification=verify_chain(proof,expected)
    for name,value in [('proof',proof),('expected',expected),('chain-verification',verification)]:
        (run/(name+'.json')).write_text(json.dumps(value,indent=2),encoding='utf8')
    journal=run/'public-example-UNKNOWN.sqlite'
    initialize(journal)
    head=observe_unknown(journal,source_bytes=(SOURCES/'public-ledger-tail.raw').read_bytes(),
             source_ref='https://market.ourolabs.ai/api/ledger#seq=202',
             reason='Public other-party checkout payment observed; original canonical contract/wrapper unavailable. No new contract_id invented.',
             expected_head='0'*64)
    context=build_context(journal,expected_head=head,chain_inputs=[{'source_ref':str(rpc.relative_to(ROOT)),'proof':proof,'expected':expected}])
    (run/'model-context.json').write_text(json.dumps(context,indent=2),encoding='utf8')
    replay_cmd=[sys.executable,str(HERE/'transaction_replay.py'),str(journal),'--expected-head',head]
    a=subprocess.check_output(replay_cmd);b=subprocess.check_output(replay_cmd)
    if a!=b:raise AssertionError('restart replay not byte stable')
    (run/'replay.json').write_bytes(a)
    paths=[HERE/n for n in ['transaction_evidence.py','transaction_replay.py','chain_evidence.py','transaction_context.py','test_transaction_evidence.py','verify_transaction_evidence.py']]
    receipt={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,
             'source_hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
             'real_public_example_not_own_trade':True,'chain_status':verification['status'],
             'payment_status':context['payment_status'],'restart_replay_byte_identical':a==b,
             'journal_head':head,'market_wire_changed':False,'live_state_changed':False,
             'complete_contract_schema_available':False,'official_event_shape_available':True,
             'remaining':['Complete canonical contract schema/wrapper missing','No authentic prior contract-to-checkout binding','Fee transaction not independently verified','No own settlement attested','No full consensus/inclusion proof','No generated observability tool or runtime context installation']}
    (run/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    print(json.dumps({'run':str(run),'receipt':receipt},indent=2))
    return int(any(c['returncode'] for c in checks))

if __name__=='__main__':raise SystemExit(main())
