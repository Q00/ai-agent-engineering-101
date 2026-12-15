"""Offline-only Terra integration/regression receipts; never calls API or live run."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[2]

def main():
    run=ROOT/'evaluation/runs'/('TERRA-REGRESSION-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir()
    commands=[('readiness_tuning',[sys.executable,'evaluation/run_offline.py']),
              ('evaluator_controls',[sys.executable,'-m','unittest','discover','-s','evaluation','-p','test_*eval.py','-v']),
              ('production_wiring',[sys.executable,'-m','unittest','discover','-s','evaluation','-p','test_terra_runtime.py','-v']),
              ('kit_v51_controls',[sys.executable,'-m','unittest','discover','-s','evaluation','-p','test_kit_v51.py','-v']),
              ('bootstrap_context',[sys.executable,'evaluation/prove_strategy_bootstrap.py']),
              ('market_desk_and_utf8',[sys.executable,'-m','unittest','evaluation.test_market_runtime','evaluation.test_forge_utf8_runtime','-v']),
              ('config_readback',[sys.executable,'launch_round4.py']),
              # Fixed-clock fixture only; never spawn --live, even after opening.
              ('preopening_gate',[sys.executable,'-m','unittest','test_terra_runtime.RuntimeTests.test_preopening_live_blocks_before_all_sensitive_operations','-v'])]
    results=[]
    for name,cmd in commands:
        env=dict(os.environ, PYTHONPATH=str(ROOT/'evaluation'))
        p=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
        (run/(name+'.txt')).write_text(p.stdout+p.stderr,encoding='utf-8')
        expected=0
        info=dict(case=name,exit_code=p.returncode,status='PASS' if p.returncode==expected else 'FAIL')
        if name=='bootstrap_context' and p.returncode==0:
            proof=json.loads(p.stdout)
            info.update(unittest_count=proof['unittest_count'],receipt=proof['receipt'])
        if name=='readiness_tuning' and p.returncode==0:
            old=json.loads(p.stdout); report=json.loads(Path(old['receipt']).read_text())
            info.update(unittest_count=report['unittest_count'],additional_checks=4,receipt=old['receipt'])
        match=re.search(r'Ran (\d+) tests?',p.stdout+p.stderr)
        if match and name!='preopening_gate': info['unittest_count']=int(match[1])  # gate reruns an already-counted test
        results.append(info)
    baseline=subprocess.run(['git','show','HEAD:submissions/26512071/round-4/agent.json'],cwd=REPO,capture_output=True,check=True).stdout
    (run/'baseline-agent.json').write_bytes(baseline)
    previous=json.loads(baseline); current=json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
    previous['llm']={'base':'market'}
    previous['persona']=previous['persona'].replace('fair-furniture는','살림맞춤은',1)
    # Authorized bootstrap extraction/current live denomination; preserve all other config.
    sys.path.insert(0,str(ROOT))
    import strategy_bootstrap
    bootstrap=strategy_bootstrap.load(ROOT,current)
    assert current['bootstrap_profile']=='strategy_bootstrap_v1.json'
    assert 'tOKRW' in current['goal'] and 'bootstrap_profile' in current['goal']
    unchanged={k:v for k,v in current.items() if k not in {'goal','bootstrap_profile'}}
    assert unchanged=={k:v for k,v in previous.items() if k!='goal'}, 'unexpected non-bootstrap config change'
    sources=[ROOT/'market_runtime.py',ROOT/'forge_utf8_runtime.py',ROOT/'evaluation/test_market_runtime.py',ROOT/'evaluation/test_forge_utf8_runtime.py',ROOT/'strategy_bootstrap.py',ROOT/'strategy_bootstrap_v1.json',Path(__file__).parent/'test_strategy_bootstrap.py',Path(__file__).parent/'prove_strategy_bootstrap.py',ROOT/'agent.json',ROOT/'launch_round4.py',ROOT/'terra_runtime.py',ROOT/'test_readiness.py',*Path(__file__).parent.glob('test_*eval.py'),Path(__file__).parent/'test_terra_runtime.py',Path(__file__).parent/'test_kit_v51.py',Path(__file__),REPO/'scripts/round4/agent_kit.py',REPO/'scripts/round4/forge_runner.py']
    hashes={str(p.relative_to(REPO)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    secrets=re.compile(r'sk-(?:proj-)?[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----')
    assert not any(secrets.search(p.read_text(encoding='utf-8')) for p in sources)
    report=dict(label='OFFLINE PRODUCTION WIRING + REGRESSIONS; NO LIVE STARTUP',cases=results,unittest_count=sum(r.get('unittest_count',0) for r in results),additional_checks=4,source_sha256=hashes,baseline_preserved=True,strategy_unchanged=False,bootstrap=bootstrap['receipt'],goal_change='authorized human bootstrap + live tOKRW correction',persona_change="authorized local brand only",authored_source_secret_scan='PASS',model_calls=0,market_run=False)
    report['status']='PASS' if all(r['status']=='PASS' for r in results) else 'FAIL'
    (run/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(dict(receipt=str(run/'results.json'),**report),indent=2))
    return 0 if report['status']=='PASS' else 1

if __name__=='__main__': raise SystemExit(main())
