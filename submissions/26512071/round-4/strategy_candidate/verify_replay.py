"""Independent subprocess replay against a frozen hand-written synthetic oracle.
Only writes to a NEW explicitly-owned evaluation run directory. No market/model.
"""
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent


def projection(response, after=False):
    items={row['sku']:row for row in response['restock']['items']}
    if after:
        return dict(paid_n=response['paid_n'],fast_target=items['fast']['target'],
                    fast_quantity=items['fast']['quantity'],slow_quantity=items['slow']['quantity'],
                    proposal_spend=response['restock']['proposal_spend'])
    return dict(paid_n=response['paid_n'],inquiry_n=response['inquiry_n'],unresolved_n=response['unresolved_n'],
                reserved_liability=response['restock']['reserved_liability'],fast_target=items['fast']['target'],
                fast_quantity=items['fast']['quantity'],slow_quantity=items['slow']['quantity'],
                selected_merchant=response['rfq']['selected']['merchant_id'],payable=response['rfq']['payable'],
                ask=response['pricing'][0]['ask'])


def evaluate(run):
    run=Path(run)
    run.mkdir(parents=True,exist_ok=True)
    if any(run.iterdir()):
        raise ValueError('replay output directory must be empty; preserve old receipts')
    sources=list(HERE.glob('*.py'))+list((HERE/'fixtures').glob('*.json'))
    protected=[ROOT/'agent.json',ROOT/'terra_runtime.py',ROOT/'launch_round4.py',
               ROOT/'logs/offline-tests.log',ROOT.parents[2]/'scripts/round4/agent_kit.py',
               ROOT.parents[2]/'scripts/round4/forge_runner.py']+list((ROOT/'tools').rglob('*'))
    protected=[p for p in protected if p.is_file()]
    def hashes(paths):
        return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
    before_hash=hashes(sources+protected)
    fixture=json.loads((HERE/'fixtures/before.json').read_text(encoding='utf-8'))
    expected=json.loads((HERE/'fixtures/oracle.json').read_text(encoding='utf-8'))
    def call(name, request):
        raw=json.dumps(request,ensure_ascii=False,sort_keys=True).encode('utf-8')
        (run/(name+'.input.json')).write_bytes(raw)
        p=subprocess.run([sys.executable,str(HERE/'cli.py')],input=raw,capture_output=True,cwd=ROOT,timeout=30)
        (run/(name+'.stdout.json')).write_bytes(p.stdout)
        (run/(name+'.stderr.txt')).write_bytes(p.stderr)
        assert p.returncode==0,(name,p.returncode,p.stdout,p.stderr)
        answer=json.loads(p.stdout)
        assert answer['purchase_authorized'] is False and answer['side_effects']==[]
        return answer,p.stdout
    first,first_bytes=call('before',fixture)
    replay=copy.deepcopy(fixture)
    replay['state']=json.loads(json.dumps(first['state']))
    # New process reloads returned state and re-ingests every original source.
    restart,restart_bytes=call('restart-dedupe',replay)
    replay['events']=json.loads((HERE/'fixtures/new_paid_events.json').read_text())
    after,after_bytes=call('after-new-paid',replay)
    replay['state']=after['state']
    duplicate,duplicate_bytes=call('after-new-paid-duplicate',replay)
    actual_before=projection(first)
    actual_after=projection(after,True)
    assert actual_before==expected['before'],(actual_before,expected['before'])
    assert actual_after==expected['after'],(actual_after,expected['after'])
    assert first_bytes==restart_bytes, 'restart/dedupe changed output bytes'
    assert after_bytes==duplicate_bytes, 'duplicate new evidence changed output bytes'
    assert before_hash==hashes(sources+protected),'source/protected runtime files mutated'
    result=dict(status='PASS',label=expected['label'],before=actual_before,after=actual_after,
                restart_output_byte_stable=True,duplicate_new_evidence_output_byte_stable=True,
                source_sha256=before_hash,protected_runtime_unchanged=True,model_calls=0,market_calls=0,
                wallet_operations=0,purchase_authorized=False,
                output_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(run.glob('*'))})
    (run/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    run=ROOT/'evaluation/strategy-runs'/('REPLAY-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    result=evaluate(run)
    print(json.dumps(dict(receipt=str(run/'results.json'),status=result['status'],before=result['before'],after=result['after']),indent=2))
