# 실제 실패만 대상으로 하는 1회 정정 — 재조사 금지
기존 author exit1/error_max_turns36은 실패 그대로 보존. 이번은 exact claude-opus-5-5 새 checkpoint author. 먼저 RESULT.json, installed_snapshot/logic.py, SEMANTIC_TEST_RESULTS.json, REQUEST_FORGE_02_DRAFT_NOT_SENT.md, test_forged_tool_semantics.py, vertical/driver.py만 읽고 바로 다음 행동. 원 BRIEF.md의 범위/금지사항 계속 적용.

공식 forge v1은 실제 생성 성공이나 의미적 6개 실패. 이를 미완성으로 남기는 대신 동일 새 이름 demand_bound_restock_100의 좁은 공식 market AI 정정 요청을 딱 1회 전송하는 것은 이미 승인된 범위다. 별도 부모 재승인 요구하지 말 것. 기존 safe_restock8/archive5/customer checkout 불변. 기존 REQUEST/RESPONSE/RESULT/MANIFEST 덮어쓰기 금지. correction/ 하위 새 파일 및 새 FINAL_RESULT.json/FINAL_MANIFEST.json 생성.

정정 요청은 실제 공식 schema와 실패만 전달: POST /api/supply 402 {quote,units:[{unit,sku,kind,grade,expires_at}], goods,storage,fees,forum_fees,total,pay:{to,data,wei},expires_at}; confirm 동일 POST /api/supply {quote,tx_hash}. 숫자/타입은 native 실제 코드 기준 검증. quote mode에서 결제/intent 없이 공식 raw bytes와 owner identity/time 보관, execute는 바로 이 캡처의 quote를 결제하고 새 quote POST 금지. v1 항진 integrity/임의 proof/UNKNOWN/재고/wei mismatch 실증 실패를 명시. 신뢰경계: 일반 caller/model이 작성한 dict/캡처를 인증으로 인정하면 안 됨. 시장 AI가 native8 hash-pinned 재사용 및 정확한 quote seam 수정을 선택할 수 있으나 Opus/부모가 business 알고리즘 소스 작성은 금지. 필요한 최소 사실/거절 안전은 owned 후보에만. 요구 필드가 공식 API로 증명 불가하면 확실히 blocked, 인증/조건 가짜 채우기 금지.

정정 이후 실제 설치 source/forge/event/SHA를 correction snapshot으로 보존. 기존 테스트를 새 source SHA로 명시 재핀하되 v1 결과 원본 보존(테스트 복사본 생성), 실제 official worker+SDK/FakeRPC 동일quote 검증 실행. 수동 business patch 금지. 실패시 추가 forge 없이 정확한 실패 남겨라. cap 소비하며 대조사/상태 반복 금지.

공식 업무 bridge가 통과하는 경우 candidate demand_facts/runtime를 새 tool의 같은 guard로 통합하고 실제 테스트. 미통과하더라도 남은 독립 owned fixture 작업을 이번에 완료하라: 원35 테스트/기록 그대로 보존하고 명시적 phase activation fixture 추가(same init/cap 및 source+dependency pins; dependency 변화 뒤 자동 재권한 안됨), live mutablefacts 두 건을 현재 immutable fixture로 분리/증거화. 기존 parent_existing_tests.py와 test_parent_operational_scripts.py, test_parent_sold_journal_quote.py, test_c2_vertical.py 해당 부분만 참조. 27 원자금 guard 및 영향35 숫자, phase fixture 수치 별도.

실제 테스트 실행 및 argv/cwd/exit/source SHA, 보존파일 unchanged readback, author model events 포함 FINAL_RESULT/FINAL_MANIFEST를 마지막 3turn 전 저장. 실제 결제/서명/예약/cron/release/actor/model 변경 금지. 메모리 쓰기/전역kill/venv검색 금지. 중요한 API/token/reset/auth 오류는 즉시 중단. 완료 소비자는 현재 subagent가 독립 재실행, 최종 운영소비자는 부모. 한국어 결과.
