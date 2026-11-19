"""Offline independent saved-receipt/artifact verifier. NEVER calls a model/wallet.
Usage: python verify_model_receipts.py runs/MODEL-... .
Exit 0 means receipts internally consistent, NOT that every candidate passes.
"""
from pathlib import Path
import hashlib
import json
import shutil
import sys
import tempfile
from unittest.mock import patch
import run_model_eval as e

def main():
    run=Path(sys.argv[1]).resolve()
    sys.path.insert(0,str(e.REPO/'scripts/round4'))
    import agent_kit as kit
    rows=lambda n:[json.loads(x) for x in (run/n).read_text(encoding='utf-8').splitlines()]
    responses=rows('provider-responses.jsonl'); requests=rows('requests.jsonl'); moves=rows('raw-moves.jsonl')
    budget=json.loads((run/'budget.json').read_text())
    assert len(requests)==len(responses)==len(moves)==budget['requests_reserved']<=24
    assert all(r['max_tokens']<=4000 for r in requests)
    assert {r['model'] for r in responses}=={'gpt-4.1-mini-2025-04-14'}
    assert [r['request'] for r in requests]==list(range(1,len(requests)+1))
    usage={k:sum(r['usage'][k] for r in responses) for k in ['prompt_tokens','completion_tokens','total_tokens']}
    cached=sum(r['usage'].get('prompt_tokens_details',{}).get('cached_tokens',0) for r in responses)
    # Retrieved official pricing saved separately, not a billed-dollar claim.
    estimated_usd=((usage['prompt_tokens']-cached)*0.4+cached*0.1+usage['completion_tokens']*1.6)/1_000_000
    forge_inputs=rows('forge-inputs.jsonl')
    fixture=json.loads((e.HERE/'scenarios.json').read_text())
    class NoSigner:
        url=None
        def grant(self,*a): return None
        def revoke(self,*a): raise AssertionError('forbidden capability')
    ctx=dict(tokens={},addresses={},signer=NoSigner(),market='https://fixture.invalid',name='SAVED GENERATED FIXTURE EVAL')
    artifacts=run/'model-artifacts'; artifacts.mkdir(exist_ok=True)
    candidates={
        'baseline-v2':run/'sandbox/tools/.deprecated/fixture_memory@2',
        'revised-v3':run/'sandbox/tools/fixture_memory',
    }
    if not candidates['baseline-v2'].exists(): candidates['baseline-v2']=run/'sandbox/tools/fixture_memory'
    report={'receipt_checks':'PASS','usage':usage,'cached_input_tokens':cached,'estimated_api_usd_not_invoice':estimated_usd,'pricing_source':'https://developers.openai.com/api/docs/models/gpt-4.1-mini','provider_calls':len(responses),'models':sorted({r['model'] for r in responses}),'candidates':{},'tool_env_keys_observed':[]}
    real_run=kit.subprocess.run
    env_sets=[]
    def observe(*args,**kw):
        keys=sorted(kw.get('env',{}))
        assert not any('KEY' in k.upper() or 'TOKEN' in k.upper() for k in keys)
        env_sets.append(keys)
        return real_run(*args,**kw)
    for label,source in candidates.items():
        exported=artifacts/label/'tools/fixture_memory'
        if not exported.exists(): shutil.copytree(source,exported)
        record=json.loads((exported/'forge.json').read_text())
        for name,h in record['sha256'].items(): assert hashlib.sha256((exported/name).read_bytes()).hexdigest()==h
        logic=(exported/'logic.py').read_text(encoding='utf-8')
        assert any(x.get('logic')==logic for x in forge_inputs),'artifact not equal to actual model forge source'
        with tempfile.TemporaryDirectory(prefix='SAVED-REPLAY-',dir=run) as d:
            root=Path(d); (root/'logs').mkdir(); shutil.copytree(exported,root/'tools/fixture_memory')
            with patch.object(kit.subprocess,'run',observe):
                box=kit.Toolbox(root,ctx)
                result=e.check_tool(box,fixture,root)
            report['candidates'][label]={'forge_record':record,'independent_checks':result}
    report['tool_env_keys_observed']=sorted({k for keys in env_sets for k in keys})
    report['counts']={label:{s:sum(x['status']==s for x in info['independent_checks']) for s in ['PASS','FAIL']} for label,info in report['candidates'].items()}
    latency=[x['seconds'] for x in rows('calls.jsonl')]
    import statistics
    report['provider_latency_seconds']={'sum':sum(latency),'median':statistics.median(latency),'max':max(latency)}
    target=run/('verified-'+__import__('uuid').uuid4().hex[:8]+'.json')
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'receipt':str(target),'counts':report['counts'],'usage':usage,'estimated_api_usd_not_invoice':estimated_usd,'latency':report['provider_latency_seconds'],'tool_env_keys_observed':report['tool_env_keys_observed']},indent=2))
    return 0
if __name__=='__main__': raise SystemExit(main())
