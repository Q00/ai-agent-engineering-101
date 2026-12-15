# SALE_SERVICE 완성 보고 (COMPLETION_20261201) — 작성자 claude-opus-5-5, 배포 안 함

**배포 안 함.** Root, 지갑, actor, 크론, 재무 파일, 원본 native 파일, 인증서는 수정하지 않았습니다. liveModel/JWT/quote/pay/sign/settle/join은 실행하지 않았습니다. 네트워크도 쓰지 않았습니다(로컬 fixture market만 사용). git 명령은 실행하지 않았습니다.

## 테스트 근거 (receipts: `completion_receipts/slices/`)
- RED: `RED.stdout/stderr/exit.txt` — 13개 중 errors 12, failures 1, exit=1 (구현 전 상태).
- GREEN: `GREEN.stdout/stderr/exit.txt` — `python -m unittest -v test_sale_service test_sale_service_slices`, 13 OK, exit=0.
  - 중간 실패 기록: GREEN1(fixture market이 listings 경로에도 inventory를 반환하던 테스트 버그), GREEN3(Windows venv launcher 때문에 PID가 달라 보인 문제. READY pid와 rollback ACK pid가 같은 서버 프로세스인지 비교하도록 수정).
- 원본 회귀: `REGRESSION_original.*` — `python -m unittest test_sale_native test_boundary_ownership test_boundary_toolbox test_hermes_correction test_service_composition`, 21 OK, exit=0. 모든 suite의 tearDownClass가 실행 전후 보호 파일 해시가 같은지 assert합니다.
- 자식 프로세스 동시성: `CLAIM_RACE ['won','taken'×5]` — 프로세스 6개 중 1개만 claim에 성공했습니다.
- CLI 서브프로세스 실제 경로: `CLI_SUBPROCESS {"server_pid_ack":true,"card_one_sku":true,"jwt_sig_recovers_shop":true,"rollback_exit":0,"server_exit":0}`.

## 슬라이스별 결과
1. **start**: `start --mode fixture`는 HTTP 서버를 실제로 띄웁니다(HOLD 조합: hold_maintenance 패치를 임시 서브클래스에 적용, 전역 SDK는 그대로). 경로는 HTTP → SDK Toolbox → 원본 forge_runner → HTTP Signer이고, rollback ACK가 오면 exit 0으로 종료합니다. 활성화 상태의 카드는 원본 동적 카드(identity/interfaces/wallets 유지)를 기반으로 하며, `products`에는 선택된 SKU 하나(C, native 가격)만 있고 typed skill `inputSchema`(sku 필수, qty=1)가 붙습니다. 일반 대화(text)는 `unsupported_request`로 정직하게 거절합니다. **production start는 HOLD(exit 4)로 끝납니다.** 이유는 `production_serve_requires_parent_hold_launch_composition`입니다. PARENT_HOLD_LAUNCH → decision_transport_launch의 app에 runtime을 주입하는 seam이 아직 연결되지 않았습니다. (미완료)
2. **price provider**: `provide_price`는 root의 원본 producer 산출물(proposal/bounds)에 대해 **원본 native `price_reader.state`를 실제로 실행**합니다. reader_price와 proposal_price가 같아야 하고, 정확한 unit/SKU/grade, 원본 TTL을 씁니다. activation에는 proposal sha256과 ttl_expires_at이 바인딩되며 `not_after > ttl`은 `ttl_renewal_beyond_price_ttl`로 거절합니다. proposal 바이트가 바뀌면 `price_source_drift`, TTL이 지나면 `price_reader_not_active`/`price_ttl_expired`로 거절합니다. `artifact_publication=False`이고 readOnly collector는 건드리지 않습니다. 실제 Root에 대한 `provide-price --mode production` 결과는 **REFUSED price_reader_not_active**(exit 4)입니다. 9692 proposal이 만료되었기 때문이며 의도한 동작입니다. **미완료:** localhost prices RPC의 seal 검증, wrongto/forged move 거절, 원자적 generation publication과 rollback 코드는 구현하지 않았습니다. fresh official 가격은 parent가 원본 producer를 실행해야 생깁니다.
3. **authority**: `opened_by` 검사를 없애고 parent 전용 HMAC-SHA256으로 바꿨습니다. 서명 범위는 `bind={root, wallet, shop_url, market, source_closure(sale_service.py, sale_native.py, SDK 4개), generation}`입니다. 키가 없으면 `authority_key_absent`, 서명이 없으면 `authority_absent`, 변조되거나 다른 키면 `authority_mac`, root/wallet/source가 drift하면 `authority_bind`로 fail-closed합니다. fixture 모드로 real Root나 official market을 쓰면 거부하고, production 모드는 real Root와 https official market을 요구합니다. unit claim은 공유 `--state-dir`에 `CLAIM_<unit>.json`을 O_CREAT|O_EXCL로 만듭니다. 해제하거나 stale 상태를 이유로 빼앗지 않습니다. `SIGN_JOURNAL.jsonl`은 fsync하며 PRESIGN → SIGNED → HANDOFF/HANDOFF_WITHHELD 순서로 기록합니다. 같은 task가 다시 오면 `task_already_signed`(jwt_sha256 포함)로 거절합니다. claim 이후 sign 이전에 실패하면 claim을 유지하고 `presign_unresolved_parent_review`로 parent 검토를 기다립니다. 재무 예산 DB와 nonce는 건드리지 않았습니다. 제한: `generation` 단조 증가는 검사하지 않습니다. real wallet 신원은 bind 값과 ctx 주소를 비교하는 것으로만 확인합니다.
4. **비용**: 잘못된 `DUE_CONTRACT_VERIFIED`/`DUE_KEYS`를 제거했습니다. 실제 계약 필드 `storage_due_with_next_lot`, `storage_per_day`, `storage_charged_every_seconds`, unit `cost`/`kind`를 씁니다. net = price − maroo shop fee − 8757.175 − 전체 shop due(unit에 대한 보수적 **상한**, 검증된 배분이 아님) − ceil(spd × goods base(3190+7742, food 제외) × (900s 버퍼 + 1 과금주기)/86400) 이며 0보다 커야 합니다. 필드가 없으면 0으로 보지 않고 거절합니다. due 5296은 상수가 아니라 fresh 값이며, 9692 가격에서는 `cost_net_not_positive`가 납니다. 위 검사는 sign 직전과 JWT handoff 직전에 다시 합니다. drift가 생기면 JWT를 보류하되 obligation 기록은 유지합니다. 고지 사항: `disclosure`에 UNVERIFIED allocation을 명시했고, 이미 발급된 JWT는 회수할 수 없으며, 무기한의 미래 정산 비용은 보장하지 않습니다. metadata.from은 `buyer_claim_verified:false`로 기록하고, 구매자 인증이나 주문을 선행 조건으로 만들지 않았습니다.

## 실행 argv (venv 인터프리터: `Root/.venv/Scripts/python.exe`, cwd: SALE_NATIVE_OPUS_20261201)
- provider (실제 실행, exit 4 REFUSED): `python sale_service.py provide-price --mode production --state-dir completion_receipts/slices/cli_state`
- production start (실제 실행, exit 4 HOLD): `python sale_service.py start --mode production --state-dir completion_receipts/slices/cli_state`
- production start (parent 전용, 자리표시): `python sale_service.py start --mode production --activation <PARENT_SIGNED_ACTIVATION.json> --authority-key-file <PARENT_PRIVATE_HMAC_KEY> --state-dir <SHARED_STATE_DIR>` → 현재는 composition이 연결되지 않아 HOLD입니다.
- fixture start (테스트 m에서 실제 실행): `python sale_service.py start --mode fixture --activation <tmp>/act.json --authority-key-file <tmp>/key --state-dir <tmp>/state --fixture-config <tmp>/cfg.json`
- rollback: `python sale_service.py rollback --state-dir <STATE_DIR> [--activation-id <id>] --wait 20` (새 발급만 중단하며, 발급된 JWT는 회수하지 않음)
- status: `python sale_service.py status --state-dir <STATE_DIR>` (exit 0)

## 매니페스트 및 보호 파일
- `slices/SOURCE_MANIFEST.json`: 후보 파일 전체의 경로와 SHA, source_closure_sha 6451e33b41772f4f….
- `slices/PROTECTED_AFTER.json`: 보호 파일 26개 중 25개가 PROTECTED_BEFORE와 같습니다. 다른 1개는 `decision_transport_launch.py`입니다. 이 파일은 parent의 inventory bridge 수정 대상으로 보고되었고(manifest 404906e0…), mtime 1796059135는 이번 세션보다 앞섭니다. 이번 author는 소유 디렉터리 밖에 쓰지 않았습니다. 각 suite 내부의 실행 전후 해시 assert는 모두 통과했습니다.
- 수정 전 백업: `slices/sale_service.before.py`, `slices/test_sale_service.before.py`. 패치 스크립트: `slices/patch_service.py`.
- 이전 fixture 수정 사항(명시적 교정): FIXTURE cost approval을 없애고, 교정된 계약 필드를 가진 `ContractMarket`(fixture 값 due=0, spd=.12)과 HMAC 서명 activation으로 바꿨습니다. assertion은 완화하지 않았습니다.
- fixture 시계: 만료된 9692 proposal은 실시간으로는 native reader가 거절합니다. 그래서 CLI fixture는 `fixture_clock`(fixture 전용 시계 shim, in-process 테스트와 같은 방식)을 사용합니다.

## 남은 차단 사항 (완료되지 않은 인수 항목)
1. production serve가 PARENT_HOLD_LAUNCH/decision_transport_launch app에 연결되지 않았습니다.
2. fresh official 가격이 없습니다(parent producer 실행 필요). prices RPC seal 검증, forged move 거절, generation publication과 rollback 코드도 구현하지 않았습니다.
3. generation 단조 증가를 검사하지 않습니다. 여러 서비스가 claim을 공유하려면 같은 `--state-dir`를 써야 하며, 이는 parent 운영 규칙입니다.
4. 실제 비용/결과/exit 정보는 외부 모니터링에 맡깁니다. 이 보고서는 위 테스트 출력 외의 성공을 주장하지 않습니다.
