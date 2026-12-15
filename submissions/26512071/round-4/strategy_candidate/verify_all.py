"""One no-model validation entrypoint; immutable per-run receipts, no deployment."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent


def main():
    run=ROOT/'evaluation/strategy-runs'/('ALL-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir(parents=True)
    cmds=[('strategy',[sys.executable,'-m','unittest','discover','-s','strategy_candidate','-p','test_*.py','-v']),
          ('replay',[sys.executable,'strategy_candidate/verify_replay.py']),
          ('marketing_replay',[sys.executable,'strategy_candidate/verify_marketing.py']),
          ('terra',[sys.executable,'evaluation/run_terra_regressions.py'])]
    cases=[]
    for name,command in cmds:
        p=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=240)
        (run/(name+'.stdout.txt')).write_text(p.stdout,encoding='utf-8')
        (run/(name+'.stderr.txt')).write_text(p.stderr,encoding='utf-8')
        case=dict(case=name,status='PASS' if p.returncode==0 else 'FAIL',exit_code=p.returncode,command=command)
        if name=='strategy':
            match=re.search(r'Ran (\d+) tests?',p.stderr+p.stdout)
            case['unittest_count']=int(match[1]) if match else 0
        if p.returncode==0 and name in {'replay','marketing_replay','terra'}:
            report=json.loads(p.stdout)
            case['receipt']=report['receipt']
            child=json.loads(Path(report['receipt']).read_text(encoding='utf-8'))
            if name=='terra':
                case['unittest_count']=child['unittest_count']
                case['additional_checks']=child['additional_checks']
        cases.append(case)
    sources=list(HERE.glob('*.py'))+list(HERE.glob('*.md'))+list((HERE/'fixtures').glob('*.json'))+[ROOT/f for f in ('STRATEGY_BOOTSTRAP.md','strategy_bootstrap.py','strategy_bootstrap_v1.json','STRATEGY_CANDIDATE.md','MARKETING_CANDIDATE.md','agent.json','terra_runtime.py','preview.py','app/index.html','SETUP.md')]
    secret_pattern=re.compile(r'sk-(?:proj-)?[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}')
    secret_scan_pass=not any(secret_pattern.search(p.read_text(encoding='utf-8')) for p in sources)
    results=dict(status='PASS' if secret_scan_pass and all(c['status']=='PASS' for c in cases) else 'FAIL',
                 authored_source_secret_scan='PASS' if secret_scan_pass else 'FAIL',
                 label='OFFLINE HUMAN STRATEGY CANDIDATE; NO MODEL/MARKET ACTIVATION',cases=cases,
                 unittest_count=sum(c.get('unittest_count',0) for c in cases),
                 additional_checks=sum(c.get('additional_checks',0) for c in cases),
                 source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(sources)},
                 model_calls=0,market_calls=0,purchase_authorized=False)
    (run/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(dict(receipt=str(run/'results.json'),**results),indent=2))
    return 0 if results['status']=='PASS' else 1


if __name__=='__main__':
    raise SystemExit(main())
