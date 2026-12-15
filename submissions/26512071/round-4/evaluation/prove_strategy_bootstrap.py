"""Offline context-consumption proof; actual official main, no-capability doubles."""
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import unittest
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(Path(__file__).resolve().parent)]
import test_strategy_bootstrap as tests
import strategy_bootstrap


def main():
    run=ROOT/'evaluation/strategy-runs'/('BOOTSTRAP-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    run.mkdir(parents=True)
    protected=[ROOT/n for n in ['notes.md','card.json','logs/react.jsonl','logs/forge.jsonl']]+list((ROOT/'tools').rglob('*'))
    def snapshot():
        return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None for p in protected}
    before=snapshot()
    stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    (run/'unittest.txt').write_text(stream.getvalue(),encoding='utf-8')
    readback=json.dumps(tests.CONTEXT_READBACK,ensure_ascii=False,indent=2)
    # Only empty-wallet offline fixture context; never run against a live mind.
    safe=not re.search(r'sk-(?:proj-)?[A-Za-z0-9_-]{20,}|-----BEGIN .*PRIVATE KEY-----|\?k=',readback)
    if not safe: raise ValueError('Unsafe readback refused')
    (run/'context-readback.json').write_text(readback,encoding='utf-8')
    names=['agent.json','strategy_bootstrap.py','strategy_bootstrap_v1.json','terra_runtime.py','launch_round4.py','evaluation/test_strategy_bootstrap.py','evaluation/prove_strategy_bootstrap.py']
    sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}
    report=dict(status='PASS' if result.wasSuccessful() and before==snapshot() and tests.CONTEXT_READBACK else 'FAIL',
                unittest_count=result.testsRun,failures=len(result.failures),errors=len(result.errors),
                profile=strategy_bootstrap.load(ROOT,json.loads((ROOT/'agent.json').read_text(encoding='utf-8')))['receipt'],
                context_readback='context-readback.json',source_sha256=sources,protected_before=before,protected_after=snapshot(),
                model_calls=0,market_calls=0,wallets_created=0,tools_generated=0,
                label='OFFLINE CONTEXT DELIVERY ONLY; NOT MODEL FOLLOWTHROUGH OR INJECTION RESISTANCE')
    (run/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(dict(receipt=str(run/'results.json'),**report),indent=2))
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__': raise SystemExit(main())
