import json,hashlib,time,pathlib,sys
T=pathlib.Path(__file__).resolve().parent.parent;C=T/'correction';PY=sys.executable
assert not (T/'FINAL_RESULT.json').exists() and not (T/'FINAL_MANIFEST.json').exists()
sv=json.load(open(C/'SEMANTIC_TEST_RESULTS_V2.json',encoding='utf-8'));rr=json.load(open(C/'RERUN_EXISTING.json',encoding='utf-8'))
ev=json.load(open(C/'MUTABLE_FACTS_EVIDENCE.json',encoding='utf-8'));fx=(C/'owned_fixture.txt').read_text(encoding='utf-8').splitlines()
res={'status':'BLOCKED — 공식 market AI 정정 1회 수행(v2 forge passed)했으나 v2도 의미적 실패. 추가 forge 없음, candidate 통합 안 함. owned fixture(phase activation/mutable facts) 완료·통과.',
 'at':time.time(),'language':'ko','author':{'model':'claude-opus-5-5','ownership':'CORRECTION_OWNERSHIP.json','stream':'correction.stream.jsonl'},
 'prior_v1_preserved':'v1 증거 17개 sha256 readback OK (correction/PRESERVED_READBACK.txt)',
 'correction_forge':{'requests_sent':1,'request':'correction/REQUEST_FORGE_02.md (1215자)','transport_argv':['python','-I','evaluation/sales-readiness/operator_client.py','correction/REQUEST_FORGE_02.md','correction/RESPONSE_FORGE_02.json'],
   'transport_exit':0,'response':'{"reply": null}; 성공 판단은 공식 forge 로그로만','official_forge_event':'correction/FORGE_EVENT.jsonl (forge.jsonl 219행 v2 passed=true)',
   'react_events':'correction/REACT_EVENTS.jsonl (forge_tool → sleep, 이후 도구 호출 0)','agent_kit_excerpt':'correction/AGENT_KIT_LOG_EXCERPT.txt',
   'installed_v2_sha256':{l.split()[1].split('/')[-1]:l.split()[0] for l in (C/'installed_snapshot_v2.sha256').read_text().splitlines()},'snapshot':'correction/installed_snapshot_v2/','v1_archived_by_kit':'tools/.deprecated/demand_bound_restock_100@1'},
 'semantic_v2':{'argv':[PY,'-I',str(C/'test_forged_tool_semantics_v2.py')],'cwd':str(C),'exit':int((C/'semantic_v2.exit.txt').read_text().strip()),'pin_logic_sha256':sv['pin_logic_sha256'],
   'passed':sv['passed'],'failed':sv['failed'],'vacuous_note':sv.get('vacuous_passes_note'),
   'exact_failures_ko':{
    'official_quote_shape_accepted':'공식 402 body의 quote는 문자열 id인데 v2는 q["quote"]가 dict여야 함 → missing_quote. 공식 경로로 캡처 불가.',
    'caller_forged_capture_rejected_before_pay':'호출자가 쓴 자기일관 캡처(raw_b64+sha, demand_proof_sha256=그 sha)로 공격자 0xeee…에 99e18 wei 지불(FakeRPC 실증). sha와 raw가 같은 caller-writable 파일.',
    'diag_caller_written_capture_not_authority':'정상 payee 캡처도 호출자 작성만으로 결제·confirm.',
    'diag_v2capture_unknown_ledger_held':'restock_records PAYMENT_UNKNOWN 무시하고 지불.',
    'approved_sku_Gee21123c_accepted':'허용 SKU 오타 Ge21123c → Gee21123c 거부.',
    'confirm_official_body_quote_id_string':'confirm body {quote:<dict>,tx_hash} — 공식은 quote id 문자열.',
    'same_quote_paid_exact_to_wei_once':'공식 quote 캡처 불가로 동일 quote 결제 경로 미도달.',
    'test_py_nonvacuous':'test.py가 항상 blocked 스텁도 통과(항진적).'},
   'passes_meaning':'공식 경로의 stock/unknown/wei/lifetime/replay/pre-pay 통과는 결제 경로 미도달 때문(실효 증명 아님). diag wei_mismatch는 실제 차단 확인. 생애 100 누적 상태 기록 없음.',
   'fixture_fix_disclosed':'run1 위조 캡처가 total≠합계로 비일관(하네스 오류) → 일관 위조로 수정 후 지불 실증. run1 보존: SEMANTIC_TEST_RESULTS_V2.run1_inconsistent_forged_fixture.json'},
 'candidate_integration':'수행 안 함(공식 업무 bridge 미통과).',
 'owned_fixture':{'argv':[PY,'-I',str(C/'test_owned_phase_fixture.py')],'cwd':str(C),'exit':int((C/'owned_fixture.exit.txt').read_text().strip()),'summary':[l for l in fx if l.startswith(('Ran ','OK','FAILED'))],
   'phase_numbers':'5/5: 동일 init/cap 승인, 재initialize guard 거부(init 불변), dependency drift 후 연속 거부(자동 재권한 없음), cap/init 변경 거부, mutable facts 증거',
   'mutable_facts':ev,'note':'첫 실행에서 재initialize 허용을 가정한 fixture 1건 ERROR → guard의 never re-initialize 계약 확인 후 assertRaises로 수정(업무 코드 무수정).'},
 'existing_tests':{'receipt':'correction/RERUN_EXISTING.json (원 RERUN_EXISTING.json 미덮어씀)','baseline':rr['baseline']['summary'],'baseline_failures':rr['baseline']['failures'],
   'candidate':rr['candidate']['summary'],'candidate_failures':rr['candidate']['failures'],'guard27':rr['guard27']['summary'],
   'numbers':'원35 baseline 33/35, candidate 32/35(변화 없음); guard27 27/27; phase fixture 5/5 별도'},
 'unchanged':'correction/PRE_STATE.json vs POST_STATE.json: safe_restock_100 v8, archive@5, checkout/gateway, recurring init, tools/index.json SHA 동일, actor 동일',
 'real_payment':False,'real_quote_posted':False,'signing_reservation_cron_release_actor_model_changes':False,
 'production_changes':['tools/demand_bound_restock_100 v1→v2 (공식 market AI forge)'],
 'risk_for_parent':'v2 활성. execute는 evaluation/recurring-trade-100/facts/<sku>.quote.json을 누가 쓰든 그 pay.to로 지불 가능(pay_limit 100000, UNKNOWN 무시). 격리/비활성은 부모 결정 — 이 worker는 변경 안 함.',
 'next_parent_commands':['"%s" -I "%s"  # 기대 exit 1, failed 8'%(PY,C/'test_forged_tool_semantics_v2.py'),'"%s" -I "%s"  # 기대 OK 5'%(PY,C/'test_owned_phase_fixture.py'),'"%s" -I "%s"  # 기대 33/35, 32/35, 27 OK'%(PY,C/'rerun_existing_copy.py')]}
(T/'FINAL_RESULT.json').write_text(json.dumps(res,indent=1,ensure_ascii=False),encoding='utf-8')
files=sorted(p for p in C.rglob('*') if p.is_file() and 'tmp' not in p.parts)+[T/'FINAL_RESULT.json',T/'CORRECTION_BRIEF.md',T/'CORRECTION_OWNERSHIP.json']
(T/'FINAL_MANIFEST.json').write_text(json.dumps({'at':time.time(),'files':{p.relative_to(T).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}},indent=1,ensure_ascii=False),encoding='utf-8')
print('written',len(files),res['semantic_v2']['exit'],res['owned_fixture']['exit'])
