from pathlib import Path
import json,hashlib,importlib.util,time
T=Path(__file__).resolve().parent;R=T.parents[3];C=T/'correction'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
m=json.loads((T/'FINAL_MANIFEST.json').read_text(encoding='utf-8'));bad=[f for f,h in m['files'].items() if not (T/f).exists() or sha(T/f)!=h]
pres=json.loads((T/'PRESERVE_SOURCE_BASELINE.json').read_text(encoding='utf-8'));drift=[f for f,h in pres.items() if sha(R/f)!=h]
models={}
for n in ['author','correction']:
 rows=[json.loads(l) for l in (T/(n+'.stream.jsonl')).read_text(encoding='utf-8').splitlines()]
 models[n]={'actual_models':sorted({x.get('message',{}).get('model') for x in rows if x.get('type')=='assistant'}),'results':[{k:x.get(k) for k in ['subtype','num_turns','is_error','total_cost_usd']} for x in rows if x.get('type')=='result']}
spec=importlib.util.spec_from_file_location('phase_probe',C/'test_owned_phase_fixture.py');q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q);case=q.PhaseActivation();case.setUp()
try:empty=q.phase_authorized(case.root,dict(case.rec,pins={}),case.l)
finally:case.tearDown()
record={'at':time.time(),'status':'REJECTED_NOT_COMPLETE','manifest_files':len(m['files']),'manifest_mismatches':bad,'protected_source_drift':drift,'actual_author_events':models,'same_official_quote_bridge_verified':False,'real_payment':False,'candidate_integrated':False,'independent_counterexamples':'INDEPENDENT_DRIVER_READBACK.json','phase_fixture_rejected':{'empty_dependency_pins_returns_authorized':empty,'reason':'실제 production activation loader를 호출하지 않는 병렬 fixture 판정기. assertFalse(... and False)는 항진식. phase5/5는 실제 activation 호환성 검증 아님.'},'immutable_fixture_limit':'현재 live journal snapshot만 저장. 원래 영향받은 두 native 테스트를 immutable snapshot에서 실행하지 않았으므로 완전한 반례 검증 아님.','vertical_scope':'공식 forge_runner.Kit/guard와 local FakeRPC signer stub. 실제 전체 worker/Signer→chain 성공 검증 아님. driver exit0은 관측 성공일 뿐. 지불은 모두 fake.','next_gate':'부모가 새 demand_bound_restock_100 v2를 운영에서 격리/거부한 뒤에 후속 수정. 기존 cron 복구/activation/release는 부모 전담. 현재 배포 거절 유지.'}
(T/'INDEPENDENT_ACCEPTANCE.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(record,ensure_ascii=True));print('FINAL_MANIFEST_SHA',sha(T/'FINAL_MANIFEST.json'));print('INDEPENDENT_ACCEPTANCE_SHA',sha(T/'INDEPENDENT_ACCEPTANCE.json'))
