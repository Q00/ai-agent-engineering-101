"""Explicit one-call API proof of production adapter + official Mind/Toolbox.
No official run, wallet, signer, market, production tools or production logs.
Only invocation with --api-proof authorizes the one capped provider request.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import io
import json
import subprocess
import sys
import time
import uuid
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[2]

def main():
    if sys.argv[1:] != ['--api-proof']:
        raise SystemExit('Explicit --api-proof required (one call, <=4000 completion tokens)')
    sys.path[:0]=[str(ROOT),str(REPO/'scripts/round4')]
    import terra_runtime as rt
    import agent_kit as kit
    run=ROOT/'evaluation/runs'/('PRODUCTION-TERRA-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir()
    sandbox=run/'sandbox'; (sandbox/'logs').mkdir(parents=True)
    cfg=json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
    rt.describe(cfg)
    baseline=subprocess.run(['git','show','HEAD:submissions/26512071/round-4/agent.json'],cwd=REPO,capture_output=True,check=True).stdout
    (run/'baseline-agent.json').write_bytes(baseline)
    hashes={str(p.relative_to(REPO)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'agent.json',ROOT/'terra_runtime.py',ROOT/'launch_round4.py',Path(__file__),REPO/'scripts/round4/agent_kit.py',REPO/'scripts/round4/forge_runner.py']}
    (run/'source_sha256.json').write_text(json.dumps(hashes,indent=2))
    cfg=dict(cfg,max_steps=1,goal=cfg['goal']+'\nISOLATED CONNECTION PROOF ONLY: No market, wallets or capabilities. Output exactly {"action":"sleep","args":{"why":"isolated adapter connection proof"}}. Do not forge, write notes, or request tools.')
    class NoSigner:
        url=None
        def grant(self,*a): raise AssertionError('No capabilities')
        def revoke(self,*a): raise AssertionError('No capabilities')
    class Stop(BaseException): pass
    ctx=dict(tokens={},addresses={},signer=NoSigner(),market='https://fixture.invalid',name='ISOLATED CONNECTION PROOF')
    model=rt.TerraModel(cfg)
    box=kit.Toolbox(sandbox,ctx)
    mind=kit.Mind(sandbox,cfg,model,box,ctx,[])
    original=rt.urllib.request.urlopen
    reserved=0; responses=[]
    def observed(req,**kw):
        nonlocal reserved
        if reserved or req.full_url != rt.BASE+'/chat/completions': raise Stop('request limit/endpoint violated')
        payload=json.loads(req.data)
        assert payload['max_completion_tokens']==4000 and 'max_tokens' not in payload
        reserved+=1
        (run/'reservation.json').write_text(json.dumps(dict(requests_reserved=reserved,completion_tokens_reserved=4000)))
        (run/'request.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        with original(req,**kw) as response: raw=response.read()
        obj=json.loads(raw); responses.append(obj)
        (run/'response.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
        return io.BytesIO(raw)
    started=time.monotonic(); error=None
    try:
        with patch.object(rt.urllib.request,'urlopen',observed), patch.object(box,'forge',side_effect=Stop('forge forbidden in connection-only proof')):
            mind.run_once([])
    except BaseException as exc:
        error=type(exc).__name__  # no credential/header/body traceback logging
    result=dict(label='ONE REAL PRODUCTION ADAPTER + OFFICIAL MIND/TOOLBOX CONNECTION PROOF; NOT LIVE STARTUP',requests_reserved=reserved,provider_responses=len(responses),returned_models=[r.get('model') for r in responses],usage=[r.get('usage') for r in responses],seconds=time.monotonic()-started,error=error,wallet_load_called=False,market_run=False,production_artifacts_created=False)
    rows=[json.loads(x) for x in (sandbox/'logs/react.jsonl').read_text().splitlines()] if (sandbox/'logs/react.jsonl').exists() else []
    result['actions']=[x['action'] for x in rows]
    result['status']='PASS' if not error and reserved==len(responses)==1 and result['actions']==['sleep'] else 'FAIL'
    (run/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(receipt=str(run/'results.json'),**result),indent=2))
    return 0 if result['status']=='PASS' else 1

if __name__=='__main__': raise SystemExit(main())
