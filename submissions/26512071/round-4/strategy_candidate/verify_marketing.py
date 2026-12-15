"""New-process CLI replay against frozen synthetic marketing oracle; no model/network."""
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


def evaluate(run):
    run.mkdir(parents=True)
    request=json.loads((HERE/'fixtures/marketing_before.json').read_text(encoding='utf-8'))
    oracle=json.loads((HERE/'fixtures/marketing_oracle.json').read_text())
    protected=[ROOT/'agent.json',ROOT/'terra_runtime.py',ROOT/'launch_round4.py',ROOT/'app/index.html',ROOT/'logs/offline-tests.log',ROOT.parents[2]/'scripts/round4/agent_kit.py',ROOT.parents[2]/'scripts/round4/forge_runner.py']
    sources=[*HERE.glob('*.py'),*(HERE/'fixtures').glob('*.json')]
    def hashes(): return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(protected+sources)}
    before_hash=hashes()
    def call(name,r):
        raw=json.dumps(r,ensure_ascii=False,sort_keys=True).encode('utf-8')
        (run/(name+'.input.json')).write_bytes(raw)
        p=subprocess.run([sys.executable,str(HERE/'cli.py')],input=raw,capture_output=True,cwd=ROOT,timeout=30)
        (run/(name+'.stdout.json')).write_bytes(p.stdout)
        (run/(name+'.stderr.txt')).write_bytes(p.stderr)
        assert p.returncode==0,(name,p.stdout,p.stderr)
        a=json.loads(p.stdout)
        assert a['purchase_authorized'] is False and a['side_effects']==[]
        return a,p.stdout
    def project(a):
        m=a['marketing']; first=m['shortlist'][0]
        assert first['stock']==1 and first['expires_at']>a['as_of']
        assert first['conditions']==request['marketing']['inquiry']['conditions']
        assert first['total_credits']<=request['marketing']['inquiry']['budget']
        return dict(first_sku=first['sku'],total_credits=first['total_credits'],repeat_customer=m['repeat_customer'],paid_settled=m['metrics']['paid_settled'])
    first,raw=call('before',request)
    request['state']=copy.deepcopy(first['state'])
    request['marketing']['state']=copy.deepcopy(first['marketing']['state'])
    restarted,restart_raw=call('restart-dedupe',request)
    assert raw==restart_raw,'restart/dedupe output changed'
    request['events']=json.loads((HERE/'fixtures/new_paid_events.json').read_text())
    m=request['marketing']
    # Prior draft is immutable; changing prices never silently rewrites/reposts it.
    m['publication']=None
    m['events']=[json.loads((HERE/'fixtures/marketing_new_event.json').read_text())]
    m['task_links']=[dict(source_ref='fixture:task-link-3',task='fixture:task-3',authority_ref='fixture:intent-3',observed_time=25)]
    after,after_raw=call('new-paid',request)
    request['state']=copy.deepcopy(after['state']); m['state']=copy.deepcopy(after['marketing']['state'])
    duplicate,duplicate_raw=call('new-paid-dedupe',request)
    assert after_raw==duplicate_raw,'new evidence dedupe changed bytes'
    assert project(first)==oracle['before'],(project(first),oracle['before'])
    assert project(after)==oracle['after'],(project(after),oracle['after'])
    assert after['marketing']['metrics']['attribution']=={'unknown':1}
    assert hashes()==before_hash,'protected/source files mutated'
    report=dict(status='PASS',label=oracle['label'],before=project(first),after=project(after),restart_byte_identical=True,
                new_evidence_dedupe_byte_identical=True,protected_unchanged=True,source_sha256=before_hash,
                model_calls=0,market_calls=0,public_posts=0,purchase_authorized=False,
                output_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(run.iterdir())})
    (run/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__=='__main__':
    run=ROOT/'evaluation/strategy-runs'/('MARKETING-REPLAY-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    result=evaluate(run)
    print(json.dumps(dict(receipt=str(run/'results.json'),status=result['status'],before=result['before'],after=result['after']),indent=2))
