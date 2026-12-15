"""Hermes orchestration/verification receipt, not implementation source."""
from pathlib import Path
import datetime, hashlib, json, re, shutil, subprocess
S=Path(__file__).resolve().parents[2]
D=Path(__file__).resolve().parent
R=S.parents[2]
source=['ops_memory.py','memory_status.py','market_runtime.py','OPS_MEMORY.md','evaluation/test_ops_memory.py','evaluation/test_market_runtime.py','evaluation/test_strategy_bootstrap.py','evaluation/test_tuning.py']
deps=['agent.json','strategy_bootstrap.py','strategy_bootstrap_v1.json','forge_utf8_runtime.py']
official=['scripts/round4/agent_kit.py','scripts/round4/forge_runner.py','scripts/round4/miniapp.py','scripts/round4/market_kit.py']
def record(path):
 b=path.read_bytes(); return {'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}
manifest={str((S/n).relative_to(R)).replace('\\','/'):record(S/n) for n in source+deps}
manifest.update({n:record(R/n) for n in official})
auth=[]
for stage in ('probe','implement','correction','final','payment'):
 p=D/(stage+'.raw.jsonl')
 events=[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
 result=[e for e in events if e.get('type')=='result'][-1]
 init=[e for e in events if e.get('subtype')=='init'][0]
 generated={e['message']['model'] for e in events if e.get('type')=='assistant'}
 assert generated=={'claude-opus-5-5'}, (stage,generated)
 assert result['is_error'] is False and result['subtype']=='success'
 assert not any(e.get('subtype')=='model_refusal_fallback' for e in events)
 auth.append({'stage':stage,'stream':p.name,'stream_sha256':record(p)['sha256'],'session_id':result['session_id'],
              'actual_assistant_models':sorted(generated),'init_model':init['model'],'tools':init['tools'],
              'result_subtype':result['subtype'],'modelUsage':result['modelUsage'],
              'cumulative_session_cost_usd':result['total_cost_usd']})
base=json.loads((D/'baseline.json').read_text())
unchanged={n:record(S/n)['sha256']==base[n]['sha256'] for n in deps if n in base}
assert all(unchanged.values()),unchanged
assert json.loads((S/'agent.json').read_text(encoding='utf-8'))['llm']=={'base':'market'}
secret_re=re.compile(r'sk-(?:proj-)?[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}')
scan={n:bool(secret_re.search((S/n).read_text(encoding='utf-8'))) for n in source}
# The redaction regression deliberately includes synthetic key/PEM markers.
# Do not publish values; bind the three reviewed fixture occurrences by line/hash.
fixture='evaluation/test_ops_memory.py'
fixture_text=(S/fixture).read_text(encoding='utf-8')
fixture_matches=[{'line':fixture_text.count('\n',0,m.start())+1,'sha256':hashlib.sha256(m[0].encode()).hexdigest(),'bytes':len(m[0])} for m in secret_re.finditer(fixture_text)]
assert [m['line'] for m in fixture_matches]==[163,167,173],fixture_matches
assert not any(v for n,v in scan.items() if n!=fixture),scan
freeze=D/'reviewed-source'
freeze.mkdir(exist_ok=False)
for n in source:
 p=freeze/n; p.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(S/n,p)
receipt={'schema':'ops-memory-activation-manifest/v1','sealed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
         'status':'SOURCE_REVIEWED_OFFLINE_PASS_LIVE_ACTIVATION_PENDING','implementation_author':'Claude Opus 5.5 via Claude Code, actual claude-opus-5-5',
         'hermes_role':'scope/orchestration, independent source review, requested corrections, test execution and sealing; no substantive production implementation',
         'files':manifest,'authorship':auth,'unchanged_dependencies':unchanged,'source_secret_pattern_matches':scan,'synthetic_regression_marker_exceptions':fixture_matches,
         'tests':json.loads((D/'parent-tests.json').read_text()),'production_memory_exists_before_activation':(S/'memory/ops_memory.sqlite3').exists(),
         'activation':'Parent must verify exact owned process/generation, compare every manifest hash, then perform authorized restart and live ingest->persist->next-model-context readback. No live process touched by this child.',
         'limitations':['No cryptographic payment/chain verifier; every tool payment claim remains unverified.',
                        'MiniApp has no trusted conversation/session id; private cross-turn recall intentionally withheld.',
                        'Redaction is pattern-based, not a guarantee for arbitrary secrets in unlabeled prose.',
                        'Official agent-authored notes remain globally included by official kit; sidecar does not privatize them.',
                        'No anchored anti-rollback head; local row hashes detect corruption, not a malicious whole-store rollback/deletion.',
                        'Store historical scan is O(rows); no compaction; hot rendered context bounded to 6000 characters.',
                        'Decision-change proof uses a scripted fixture, not a measured improvement of the live professor model.']}
(D/'activation-manifest.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps({'status':receipt['status'],'manifest':str(D/'activation-manifest.json'),'tests':receipt['tests']['total_tests'],
                  'source_hashes':{n:record(S/n)['sha256'] for n in source},'authorship_sessions':sorted({a['session_id'] for a in auth}),
                  'session_cumulative_cost_usd':auth[-1]['cumulative_session_cost_usd'],'production_memory_exists':receipt['production_memory_exists_before_activation']},indent=2))
