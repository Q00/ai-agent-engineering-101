import json,hashlib,time,sys
from pathlib import Path
T=Path(__file__).resolve().parent; R=T.parents[3]
sem=json.loads((T/'SEMANTIC_TEST_RESULTS.json').read_text(encoding='utf-8')); rr=json.loads((T/'RERUN_EXISTING.json').read_text(encoding='utf-8'))
own=json.loads((T/'AUTHOR_OWNERSHIP.json').read_text(encoding='utf-8'))
res={
 'status':'BLOCKED — 공식 forge는 실제로 수행되었으나(v1 test passed) 설치된 업무 tool이 공식 API/안전 계약을 의미적으로 충족하지 못함. candidate 통합 안 함.',
 'at':time.time(),'language':'ko',
 'author_worker':{'pid':own['pid'],'birth':own['birth'],'model':'claude-opus-5-5'},
 'prior_worker_54460_birth1795746806_alive':False,
 'forge':{'requests_sent':1,'request':'REQUEST_FORGE_01.md','transport':'evaluation/sales-readiness/operator_client.py → POST 127.0.0.1:18840/api/chat user=operator (1241자)',
   'transport_attempt0':'로컬 경로 변환 오류로 요청 파일을 읽지 못해 전송 전 종료(transport_attempt0_local_path_error.stderr.log) — 네트워크 미전송',
   'transport_exit':0,'transport_exit_is_not_success':True,'response':'RESPONSE_FORGE_01.json',
   'official_forge_event':'FORGE_EVENT.jsonl (logs/forge.jsonl 218행: demand_bound_restock_100 v1 passed=true)',
   'official_react_events':'REACT_EVENTS.jsonl (react.jsonl 2289–2292: forge_tool → reply operator → reply maf1329), AGENT_KIT_LOG_EXCERPT.txt',
   'market_actor':{'pid':65312,'birth':1795708736.8082914,'unchanged':True},'market_model_provider_changed':False,
   'market_model_id_in_logs':'로그에 모델 ID 기록 없음(finish=stop만 기록); 운영 모델 변경 없음',
   'tool_calls_after_forge':0,'tools_index_json_unchanged':True,
   'installed_sha256':sem['tool_sha256'],'installed_snapshot':'installed_snapshot/'},
 'semantic_verdict':{
   'official_quote_shape':'공식 POST /api/supply 응답은 402(native@5 기준). v1은 2xx 외를 quote_http로 거절 → 공식 quote를 한 번도 캡처할 수 없음. 또한 quote_id/unit/grade/expiry/deadline 등 공식 응답에 없는 필드명을 가정.',
   'integrity':'execute의 integrity 검사는 q와 q 자신을 비교하는 항진식; raw 바이트 미저장 → 원문 SHA 재검증 불가. 손으로 쓴 캡처 파일의 pay.to(공격자 주소)로 지불됨(FakeRPC 실증).',
   'demand_prior_mandate':'demand_proof_sha256 임의 문자열(typo) 통과, prior_settlement 임의 truthy 통과, mandate_id 임의 non-None 통과.',
   'native_safety_missing':'재고 보유·미해결/UNKNOWN 원장 HOLD, wei==total*credit_wei, total==goods+storage+fees, 생애 100 tOKRW 누적 한도 검사 없음(total<=10000 credits만).',
   'confirm_endpoint':'/api/supply/confirm {quote_id,tx_hash} 가정 — native는 POST /api/supply {quote,tx_hash}. 결제 후 결과 상태 파일 미기록.',
   'test_py':'kit.testing에서 무조건 blocked 반환 → test.py는 계약을 검증하지 않음(항진적 통과).',
   'good':'잘못된 quoteID/SKU/qty/go/max_tokrw/mandate None/prior None, 만료·NaN·bool·음수·pay 누락 캡처는 네트워크·지불 전 거절; intent x모드로 재실행 이중지불 없음.'},
 'semantic_tests':{'argv':[str(R/'.venv/Scripts/python.exe'),'-I',str(T/'test_forged_tool_semantics.py')],'cwd':str(T),'exit':int((T/'semantic_test.exit.txt').read_text().strip().split('=')[1]),
   'passed':sem['passed'],'failed':sem['failed'],'receipt':'SEMANTIC_TEST_RESULTS.json','driver':'vertical/driver.py (설치 logic.py SHA 고정 + 공식 forge_runner.Kit/guard + 127.0.0.1 FakeRPC signer, 외부 connect 차단, httpx 가짜 시장)',
   'same_quote_hypothetical':'가상 2xx 응답에서만 validated q-1 == paid q-1, 정확 to/wei/data 1회, replay 차단 — 공식 402 응답으로는 도달 불가'},
 'existing_tests':{'receipt':'RERUN_EXISTING.json','original_35_baseline':{'exit':rr['baseline']['exit'],'summary':rr['baseline']['summary'],'failures':rr['baseline']['failures']},
   'original_35_candidate':{'exit':rr['candidate']['exit'],'summary':rr['candidate']['summary'],'failures':rr['candidate']['failures']},
   'guard27':{'exit':rr['guard27']['exit'],'summary':rr['guard27']['summary']},
   'note':'원35 baseline 33 / candidate 32 기록 유지(28executions/20unique는 35 전체 통과가 아님). 원 테스트 수정 없음.'},
 'candidate_integration':'수행 안 함(업무 tool 계약 미충족 → BRIEF상 통합 금지). activation phase fixture/immutable 반례 fixture 보강도 이번 gate에서 미작성.',
 'production_bridge_verified':False,'real_payment':False,'real_quote_posted':False,
 'production_changes':['ROOT/tools/demand_bound_restock_100 v1 (공식 market AI forge, 실제 actor toolbox에 로드됨)'],
 'unchanged_verified':'PRE_STATE.json vs POST_STATE.json: safe_restock_100 v8, archive@5, checkout/gateway logic, recurring init, tools/index.json SHA 동일; ROOT/demand_bound_records 미생성',
 'risk_for_parent':'demand_bound_restock_100 v1이 실제 toolbox에 활성 상태. quote 모드는 402로 항상 blocked이나 POST /api/supply(quote 생성)는 발생함. execute 모드는 demand_bound_records/<id>.json이 존재하면 원문 검증 없이 그 pay.to로 지불(signer pay_limit 100000 이내). 부모의 격리/비활성 결정 필요(이 worker는 변경하지 않음).',
 'forge_loop':'추가 forge 없음. 좁은 정정 초안 REQUEST_FORGE_02_DRAFT_NOT_SENT.md (미전송).',
 'next_parent_commands':[
   f'"{R/".venv/Scripts/python.exe"}" -I "{T/"test_forged_tool_semantics.py"}"  # 독립 재검증, 기대 exit 1, failed 6',
   f'"{R/".venv/Scripts/python.exe"}" -I "{T/"rerun_existing.py"}"  # 기대 baseline 33/35, candidate 32/35, guard27 OK',
   '부모 결정: demand_bound_restock_100 v1 격리 여부 → 승인 시에만 REQUEST_FORGE_02_DRAFT_NOT_SENT.md를 operator_client.py로 1회 전송; cron b70bd19b7859는 계속 pause 유지'],
}
(T/'RESULT.json').write_text(json.dumps(res,indent=1,ensure_ascii=False),encoding='utf-8')
files=sorted(p for p in T.rglob('*') if p.is_file() and p.name not in ('MANIFEST.json',) and 'tmp' not in p.relative_to(T).parts and '__pycache__' not in p.parts and p.suffix!='.log' or p.name in ('author.stream.jsonl',))
man={'at':time.time(),'task':str(T),'files':{p.relative_to(T).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.name!='author.stream.jsonl'},
 'note':'author.stream.jsonl/author.stderr.log는 실행 중 작성되므로 제외(부모가 종료 후 해시)',
 'installed_tool_sha256':sem['tool_sha256']}
(T/'MANIFEST.json').write_text(json.dumps(man,indent=1,ensure_ascii=False),encoding='utf-8')
print(len(man['files']))
