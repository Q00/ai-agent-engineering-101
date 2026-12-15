"""Offline evaluator. No paid-model or market mode; unique immutable receipts.
Run from any directory with the student .venv Python. Fixture tools never go
in production tools/. Provider evaluation is intentionally a separate gate.
"""
from pathlib import Path
from datetime import datetime, timezone
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unittest
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
REPO=ROOT.parents[2]

def main():
    run=HERE/'runs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir(parents=True)
    os.environ['EVAL_RUN_DIR']=str(run/'sandbox')
    sys.path[:0]=[str(HERE),str(ROOT)]
    cases=[]
    class Result(unittest.TextTestResult):
        def startTest(self,test):
            self.started=time.perf_counter()
            super().startTest(test)
        def record(self,test,status,detail=None):
            cases.append(dict(case=test.id(),status=status,seconds=round(time.perf_counter()-self.started,6),detail=detail))
        def addSubTest(self,test,subtest,err):
            if err is not None:
                self.record(subtest,'FAIL',self._exc_info_to_string(err,test))
            super().addSubTest(test,subtest,err)
        def addSuccess(self,test):
            self.record(test,'PASS'); super().addSuccess(test)
        def addFailure(self,test,err):
            self.record(test,'FAIL',self._exc_info_to_string(err,test)); super().addFailure(test,err)
        def addError(self,test,err):
            self.record(test,'ERROR',self._exc_info_to_string(err,test)); super().addError(test,err)
    suite=unittest.TestSuite([unittest.defaultTestLoader.discover(str(HERE),pattern='test_tuning.py'),unittest.defaultTestLoader.discover(str(ROOT),pattern='test_readiness.py')])
    with (run/'unittest.txt').open('w',encoding='utf-8') as out, contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
        result=unittest.TextTestRunner(stream=out,verbosity=2,resultclass=Result).run(suite)
    scripts=re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>',(ROOT/'app'/'index.html').read_text(encoding='utf-8'),re.S)
    (run/'inline.js').write_text('\n'.join(scripts),encoding='utf-8')
    # v5 baseline remains in historical receipts; exact official v5.1 import is now pinned.
    checks=[('javascript',['node','--check',str(run/'inline.js')]),('official_integrity',['git','diff','--exit-code','48195af332f3a4d35cc8b43782b993483a627bb0','--','scripts','weeks','AGENTS.md','CLAUDE.md'])]
    for name,cmd in checks:
        p=subprocess.run(cmd,cwd=REPO,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
        (run/(name+'.txt')).write_text(p.stdout+p.stderr+'\nexit_code='+str(p.returncode),encoding='utf-8')
        cases.append(dict(case=name,status='PASS' if p.returncode==0 else 'FAIL'))
    p=subprocess.run(['git','status','--porcelain','--untracked-files=all'],cwd=REPO,capture_output=True,text=True,encoding='utf-8',check=True)
    changed=[line[3:].replace('"','') for line in p.stdout.splitlines()]
    scope_ok=all(path.startswith('submissions/26512071/round-4/') for path in changed)
    (run/'scope.txt').write_text(p.stdout,encoding='utf-8')
    cases.append(dict(case='changed_path_scope',status='PASS' if scope_ok else 'FAIL'))
    candidates=[ROOT/'agent.json',ROOT/'.gitignore',*ROOT.glob('*.md'),*HERE.glob('*.py'),HERE/'scenarios.json',*HERE.glob('*.md')]
    secret_pattern=re.compile(r'sk-(?:proj-)?[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----')
    secret_hits=[str(p.relative_to(ROOT)) for p in candidates if secret_pattern.search(p.read_text(encoding='utf-8'))]
    cases.append(dict(case='authored_source_secret_scan',status='FAIL' if secret_hits else 'PASS',detail=secret_hits))
    fixture=json.loads((HERE/'scenarios.json').read_text(encoding='utf-8'))
    cases.extend(dict(case='MODEL:'+name,status='PENDING',reason='Fixture-only runner: see separate MODEL evaluation receipts for actual provider outcomes; fixture replay cannot prove model reasoning') for name in fixture['pending_model_cases'])
    files=[*candidates,ROOT/'test_readiness.py',ROOT/'preview.py',REPO/'scripts'/'round4'/'agent_kit.py',REPO/'scripts'/'round4'/'forge_runner.py']
    manifest={str(p.relative_to(REPO)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    report=dict(label='HUMAN FIXTURE OFFLINE EVALUATION; NOT AGENT-GENERATED MARKET EVIDENCE',python=sys.version,kit='v5.1',upstream_commit='48195af332f3a4d35cc8b43782b993483a627bb0',model_config=json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))['llm'],model_calls=0,wallets_created=False,market_run=False,unittest_count=result.testsRun,cases=cases,counts={s:sum(c['status']==s for c in cases) for s in ['PASS','FAIL','ERROR','PENDING']},source_sha256=manifest)
    (run/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(receipt=str(run/'results.json'),unittests=result.testsRun,counts=report['counts']),indent=2))
    return 0 if result.wasSuccessful() and all(c['status'] not in ('FAIL','ERROR') for c in cases) else 1

if __name__=='__main__':
    raise SystemExit(main())
