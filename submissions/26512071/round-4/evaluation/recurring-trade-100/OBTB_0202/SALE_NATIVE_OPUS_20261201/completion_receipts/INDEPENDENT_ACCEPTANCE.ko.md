# 독립 인수 결과 — NOT_ACCEPTED / 배포하지 않음

## 실제 저자 실행
- `SERVICE_LAUNCH.json`의 native exe 경로와 SHA256 `f6bc9de38f507c36c9a3bb0085a59a27e32156e2208252bf1707c4e3ef309114` 검증 후 CLI 1회만 실행.
- init.model exact `claude-opus-5-5` 확인. fallback/추가 저자 호출 없음.
- background terminal + process wait; finite1500초 deadline. 실제707.266초 후 종료, deadline 강제종료 아님.
- 저자 subprocess exit0, result subtype=success, num_turns26, total_cost_usd=2.4795785999999995. CLI 성공은 인수 완료가 아님.
- 첫 edit는 unique assistant message 기준9번째에 테스트 수정, 실행 소스 수정은14번째. **첫 소스 edit8턴 이내 조건 미충족.** result의26턴과 stream에서 관측한24개 response ID는 별도 계수.
- 원본 기록: `LAUNCH.json`, `INIT_VERIFIED.json`, `stream.jsonl`, `result.json`, `EXIT.json`.

## 독립 검증
`verify_completion_independent.py` 실제 실행: 기존26 + 추가8 = **34개 고유 테스트 PASS**, exit0. 실제 SDK/Toolbox/원forge_runner/HTTP Signer, fixture CLI 서버 및 별도 rollback ACK 포함. SHA 매니페스트의10개 파일 전부 최종 바이트와 일치.
로그: `independent/all34.stdout.txt`, `independent/all34.stderr.txt`, `independent/VERIFICATION.json`.

그러나 별도 `verify_completion_acceptance.py`는 **3개 FAIL / 0 error**, exit1:
1. runtime load 후 Parent activation 파일 삭제해도 `is_open()` true.
2. load 후 관측 source closure drift를 주입해도 `is_open()` true. (실제 보호파일 변조 없이 dependency injection으로 시험.)
3. 실제 ephemeral JWT 발급 뒤 GET card가 이미 의무가 생긴 unit을 계속 products에 광고.
로그: `independent/acceptance.json`, `independent/acceptance.stderr.txt`.
이 3건은 수정하지 않았으며, 승인 없는 다른 저자 구현이나 추가 모델 호출로 덮지 않음.

## 완성되지 않은 핵심
- production start는 여전히 `production_serve_requires_parent_hold_launch_composition` HOLD(exit4). 원본 PARENT_HOLD_LAUNCH와 연결 안 됨.
- provider는 기존 producer artifact를 실제 native reader로 읽지만, fresh prices RPC seal/recipient/move 검증과 원producer 전달은 미구현. 현 artifact 만료 시 정상 거절할 뿐 fresh provider 완성이 아님.
- generation 원자적 publish/rollback 및 단조성 미구현. 공유 unit claim은 caller선택 state-dir에 의존; 모든 경로가 동일 authority를 쓴다는 강제조건 없음.
- source closure에 실제 소비하는 hold_maintenance.py/price_reader.py 등이 빠짐. load 이후 authority/source 재검증 없음.
- fixture 환경 차단은 Root와 official hostname만 확인; actual wallet 금지의 독립적인 신뢰기반 증명 없음.
- cost에는 교정된 due/rate/goods/SDK fee와900초+1과금주기 buffer 및 handoff 재검사가 추가됨. 그래도 응답 시작/관측시점으로부터 무제한 지연을 fail-closed하는 별도 deadline 증명은 없음. 무한한 미래 정산 보장은 불가하며 저자도 명시.
- SourceManifest는 `slices/SOURCE_MANIFEST.json`이며 경로/SHA는 일치하지만 full deployed dependency closure는 아님.

## exact argv
아래에서 PY=`C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/.venv/Scripts/python.exe`, cwd=`.../SALE_NATIVE_OPUS_20261201`.
- `"$PY" sale_service.py provide-price --mode production --state-dir completion_receipts/slices/cli_state` → 현재 REFUSED price_reader_not_active(exit4).
- `"$PY" sale_service.py start --mode production --activation <PARENT_SIGNED_ACTIVATION.json> --authority-key-file <PARENT_PRIVATE_HMAC_KEY> --state-dir <SHARED_STATE_DIR>` → composition 미구현으로 HOLD. **실행 가능한 배포 명령으로 승인하지 않음.**
- fixture 실행(실제 테스트가 ephemeral 입력을 구성): `"$PY" sale_service.py start --mode fixture --activation <tmp>/act.json --authority-key-file <tmp>/key --state-dir <tmp>/state --fixture-config <tmp>/cfg.json`.
- `"$PY" sale_service.py rollback --state-dir <STATE_DIR> --activation-id <id> --wait 20` → 새 발급 차단/ACK; 기발급 JWT 회수 보장 아님.
- 독립 fixture 전체: `"$PY" -m unittest -v test_sale_native test_boundary_ownership test_boundary_toolbox test_hermes_correction test_service_composition test_sale_service test_sale_service_slices`.

## 파일 및 범위
저자 변경: sale_service.py, test_sale_service.py, 신규 test_sale_service_slices.py 및 completion_receipts 내부 백업/패치/로그/보고. Native seam/SDK/business/permission/cert는 매니페스트 일치. 기존 PROTECTED_BEFORE와 다른 decision_transport_launch.py는 이번 저자 이전 Parent inventory fix이며 기존 이력을 정상화하지 않음.
오케스트레이션 신규: run_service_completion.py, verify_completion_independent.py, verify_completion_acceptance.py 및 이 인수 보고.
오케스트레이터가 독립검증 스크립트를 잠시 OWNER_BATCH 바로 아래에 생성한 경로 실수는 실행 전에 owned SALE 디렉터리로 이동해 바로 정정했다. 그 임시 파일은 외부에 남지 않음. Root/runtime/financial 파일은 적용하지 않음.

**결론: 일부 안전장치와 fixture 실행은 개선됐지만 요청한 배포가능 경로는 미완성. Parent live 적용 금지.**
