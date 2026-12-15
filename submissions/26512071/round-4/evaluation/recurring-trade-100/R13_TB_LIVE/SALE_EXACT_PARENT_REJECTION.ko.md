# 독립 판정: REJECT / 미완료 — 배포·maintenance 재승인 금지

작성자 보고서보다 본 독립 반례 결과를 우선한다. 원판매 수익 목표 미달. 실제 판매 실행 없음.

## 실제 실행
- Claude CLI argv: `claude -p --model claude-opus-5-5 --max-turns 24 --max-budget-usd 4 --permission-mode bypassPermissions --output-format stream-json --verbose` (brief stdin).
- 실제 init/modelUsage 모두 claude-opus-5-5, fallback 없음. process exit=1, subtype=error_max_turns, CLI reported num_turns=25 (요청 제한은24), total_cost_usd=2.6197608. 재실행/한도증액 안 함.
- D=cwd `evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565`.
- 독립 argv `../../../.venv/Scripts/python.exe test_sale_exact_independent.py`, exit=1, 3/3 FAIL. 원문 `SALE_EXACT/parent_independent_negatives.txt`.
- 저자 suite 독립 재실행 `../../../.venv/Scripts/python.exe -m unittest -v test_sell_phase`, exit=0,19 OK. 원문 `SALE_EXACT/parent_author_suite.txt`.
- readonly `../../../.venv/Scripts/python.exe sale_phase_deploy.py --check`, exit=0 BUT deploy_ready=false; 원문 `SALE_EXACT/parent_deploy_check.json`.

## 네 반례의 before → after 실제 판정
1. 유지보수 POST: 기존 503/inner0. 새 카운팅 대체 app에서는200/inner1. 그러나 실제 public agent_app + Toolbox + actual signer 연속 positive는 미검증. **실제 Signer.do에서 허용 tool cap으로 arbitrary payload 및 동일SKU held unit payload 모두 서명됨**. 독립 테스트의 MaintenanceClosed 기대가 둘 다 실패. 새 플래그로 전체 tool 서명을 여는 형태이므로 거절. 저자의 test_D1_signer_boundary 자체가 {'sub':'x'} 임의서명 성공을 양성으로 요구한다.
2. cert/cost: 기존 invalid/missingcost activeTrue; 저자 suite에서는 서명검증/필수원가 추가로 거절. 다만 RED 저장본은 대부분 신규 market_address 인자 TypeError로 실제 결함 도달하지 못함. 전 반례의 exact RED→GREEN 완료라는 증거 아님. 인증 매입 provenance의 완전한 exact confirmed-receipt 바인딩은 추가 독립검증 필요.
3. SDK positive: 기존 echoHTTP만 양성; 새 직접 one-off checkout fixture completed와 held negative 있음. 공개 agent_app→Toolbox 경로와 분리되어 있으며 저자도 maintenance-only direct path가 reservation 생성함을 관측. 실제 public composition 완료 아님. payments_sent=[]는 fixture 결과일 뿐 실제 판매가 아니다.
4. 가격/재고: 현재 native reader active, prices={}, proposal generated_at1795799991, TTL1795803591 만료. registry Gfb75cab6=9900, proposal=7523 불일치 그대로. admit에서는 drift/expiry 거절하나 **SaleGate.active는 native price TTL 이후에도True**: 독립 세번째 FAIL. getter는 localhost18840/api/inventory GET404: 공식 SDK getter 실행증거가 아니다. **현재 physical actualSaleInventory=UNKNOWN, 검증된 판매가능 수량=0** (유효 reader price 없음). 재고0을 관측한 게 아니므로 저자 보고서의 '실제 구매 필요' 단정은 취소한다. 먼저 원래 shop_inventory_read를 실제 SDK readonly 컨텍스트로 실행해 cert/cost/expiry와 기존 authority를 확인해야 한다.

## helper 미완성
- 작성된 argv(check/deploy/rollback)는 저자보고서에 있으나 deploy는 실행 금지. --parent는 운영역할 표지일 뿐 승인검증 대용이 아니다.
- read_inventory가 존재하지 않는 로컬 route 사용. --check가 blocked 상태에도 exit0이므로 성공코드로 배포 허용하면 안 됨.
- rollback은 별도 CLI 프로세스의 hm.disable_sale_phase만 호출. 이미 로드된 gate는 activation 파일을 재확인하지 않으므로 live revocation 증거 없음.
- activate_from_file은 root launcher에서 호출되지 않음. 필요한 parent startup 통합/정확 actor restart argv는 미제출. 기존 source pin을 재갱신하지 않았고 root 전환 안 함.

## 변경 및 보존
- 저자 수정: D/sell_phase.py, D/test_sell_phase.py, D/hold_maintenance.py. 신규 D/sale_phase_deploy.py, D/SALE_EXACT_REPAIR_RECEIPT.json, D/SALE_EXACT_REPAIR_REPORT.ko.md, D/SALE_EXACT/* 증거.
- 독립 신규: D/test_sale_exact_independent.py, D/SALE_EXACT_PARENT_BEFORE.json, 본 문서 및 parent 재실행 증거.
- parent before30 source hashes 비교: 변경은 위 D의3 Python만. root Python/frozen bytes 동일. SALE_PHASE_ACTIVATION.json 없음. production restart/livequote/pay/JWT/cron/control repin 안 함.
- hold_maintenance 파일변경으로 기존 source manifest의 hash가 달라진다. 현재 actor의 install_ready가 이 파일을 매번 검증하므로 실패폐쇄될 수 있음. 안전성 통과 전 재승인/재시작하면 안 된다. 원본 바이트는 SALE_EXACT/hold_maintenance.before.py에 보존. 이 child는 root 변경/rollback 실행 안 함.

## 다음 교정 범위
추가 random fix/새scaffold 아닌 저장된 3 RED부터 exact Opus의 추가 bounded author 권한으로 signer payload binding 및 TTL 수정, real public chain fixture 연결, 실제 readonly SDK getter 연결, runtime-consumed rollback을 검증해야 한다. 이번 CLI 제한 소진으로 추가 substantive author 실행하지 않음. 이 결과를 완료/ready/실제판매로 보고하지 말 것.
