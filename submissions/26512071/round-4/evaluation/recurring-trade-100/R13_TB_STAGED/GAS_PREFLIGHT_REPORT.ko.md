# Gas preflight 단일 구현 시도 — 후보 거부, 원본 복원, 미배포

## 결론
완료/배포 준비 아님. exact `claude-opus-5-5` 실제 CLI 1회, `--max-turns 14 --max-budget-usd 2.5`, 비용 $1.2127982. 종료 exit1 / error_max_turns / runtime num_turns15. fallback/추가 모델 호출 없음. helper는 author8turn에 저장했으나 owner/native core는14turn에 적용됨. 요청한 core 조기저장 및 새 테스트 RED→GREEN 달성 못함. 새 author acceptance test 파일도 없음. 독립 부모 검증에서 후보 회귀 실패하여 candidate 전체를 보존하고 원본 두 파일 byte-exact 복원. 현재 금융 소스 변경 없음.

지정 `round-4 D evaluation` 경로는 존재하지 않음. 검색으로 확인한 `round-4/evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565`에서 실행.

## 만들어진 후보 / 검증 범위
- NativeKit readonly gas preflight, owner_batch _admit 이전 호출, exact maroo.pay/rpc/_result/_body source pin, 신규 tasklocal gas_receipts helper, BatchLedger before-sign 거절 메타데이터 보존 후보.
- 공식 scripts/round4/maroo.py:124-132: estimate tx={from,to,value:hex(wei),data:0x+bytes.hex()}, gas=eth_estimateGas 결과*12//10, gasPrice=eth_gasPrice. source algorithm digest `f2248dde916afdceb26df2e938c2bd7907dd60456d7552263e7f0c321dfe2095`. SDK/frozen/guard 수정 없음.
- 부모 `GAS_PREFLIGHT_parent_verify.py`: 실제 maroo.rpc/httpx.MockTransport로 estimate94575, gasPrice9000000000000 입력시 명시 gas_bound_above_max_gas_wei 검출. 이 direct helper probe는 run_batch 전체 zero-admission acceptance가 아님.
- 부모 `GAS_PREFLIGHT_parent_positive.py`: 같은 역사적 gas + fixture-only 충분한 예약2e18, ephemeral wallet, actual SDK Signer.do→maroo.pay→native BatchLedger→guard. preflight estimate payload와 SDK estimate payload 완전 동일, signer의 to/value/data/gas/gasPrice 일치. gas113490, fee_bound1021410000000000000, total14915410000000000000. preflight는 estimateGas/gasPrice 읽기만; 이후 positive에서 fake sendRaw1회. 실제 네트워크/지갑/지급 아님. 원금/예약 실제 행은 전혀 변경하지 않음.
- 위 양성은 direct-helper/SDK 경계 증명만이며 통합 run_batch 양성/거절 증명이 아님. 실패 당시 RPC 캡처나 과거 원문 복구도 아님.

## 실제 실패 / 미충족
- 후보 기존45: 43 PASS / 1 FAIL / 1 ERROR, exit1. test_two_unit_hold_actual_signer_do_and_revocation => gas_preflight:error. test_unknown_broadcast_blocks_rest => expected confirm1, actual0. 정확 원인 추가 수정은 하지 않음.
- 후보 exact10: 8 PASS / 2 FAIL, exit1. 동일초/동일 payload receipt 충돌로 diagnostic receipt unpersisted가 원래 exact 거절 문구를 덮음(test_neg_memo / test_red_exact_live_shape_guard_rejected). author 실행에서 실패 종류가 일부 달라 repeated-receipt 불안정성도 확인됨.
- receipt 본문+sidecar exclusive-create는 있지만 동일 거절 반복/충돌, crash 원자성/위변조/비밀누출의 새 acceptance suite 미제공. 불변 보존 성공으로 승인하지 않음.
- malformed RPC/source drift/actual run_batch zero intents/sign/pay/동일 quote 횟수/gas drift의 신규 통합 RED→GREEN 미완료. 기존 lower-case TypeError test는 그대로 보존.

## 원본 복원 후 독립 검증
정확 cwd: 본 OWNER_BATCH. interpreter: `../../../.venv/Scripts/python.exe` (round-4/.venv). PATH에 그 Scripts 추가.
1. `../../../.venv/Scripts/python.exe -m unittest test_owner_batch test_hold_run_approved_sdk -v` =>45 PASS exit0.
2. `../../../.venv/Scripts/python.exe -m unittest test_guard_rejected_exact_boundary -v` =>10 PASS exit0.
복원 baseline PASS이지 후보 GREEN 아님. StarletteDeprecationWarning 기존 유지.
각 argv/cwd/exit, 전체 stdout/stderr: GAS_PREFLIGHT_PARENT/candidate_independent.json, candidate_*.txt, restored_*.txt, final_verification.json.

## UNKNOWN / 안전 경계
final_verification.json: 전체 SQLite table별 row count/digest 전후동일=true, DB파일 SHA 전후동일=true, 선정 protected source/control/frozen hash 전후동일=true. target batch_units id1 status presign / signed_hash null / total_wei13994000000000000000 / max_gas_wei100000000000000000 유지. 실제 UNKNOWN release/clear/reconcile/실패처리 없음. 원래100 all-in과 현재 allstop/paused control 유지. 결정/가격/판매/consumer/current HOLD source 변경 없음. quote/pay/sign/JWT/join/actorrestart/cron 실제 호출 없음. 부모의 SDK 양성 로그 sent/explorer는 ephemeral MockTransport fixture임.

## SourceManifest / hash
후보는 `GAS_PREFLIGHT_PARENT/rejected_candidate/`에 보존(각 .diff 포함).
- owner_batch 후보 ee08a6a43a16bb20ce96f8c50a4320da48f4c77da22fd9af44e2959fd2d2ff4d
- native_transport 후보 7dab09f79d1c9eaa58275e0b09e998d529d90ab22cec14a6493201ddc85931d0
- gas_receipts 후보 89716e70bb720e8a5a882b5b1eb036295fbb240625d1e19cdf8cb3ff50ee5c71
- 현재 owner_batch f9787ab6993d14cea00db1df6d833496b4ba850c651d4f8981435604ebc45b24
- 현재 native_transport 602813c3f01ed6343b0171eccdd4d8ef3f15146f627831deb96249969ae51c05
후보 HOLD_SOURCES는 gas_receipts.py 의존을 추가했으나 복원 후 원래 owner/native 두 파일. 실행 approval/activation SourceManifest/pins는 갱신하지 않음. 상세 `GAS_PREFLIGHT_SOURCE_MANIFEST.json`. root gas_receipts.py는 보존본으로 이동하여 미사용. 진단 fixture receipt는 GAS_PREFLIGHT_RECEIPTS에 보존되며 실사건 영수증 아님.

## 향후 부모 제안 — 이번 단계 구현/승인 아님
승인된 새 단계에서 실패 후보만 고쳐 strict TDD/통합 회귀를 완료해야 한다. future parent는 authenticated quote 이후 exact preflight gas fee_bound를 독립 예산 판단의 입력으로 사용할 수 있으나, 현재 max_gas_wei/기존 reserve/100 all-in을 자동 상향하거나 실제 장부 재예약하면 안 된다. 상한 초과는 무조건 거절하며, signing-time 재estimate는 기존 guard가 최종 방어한다. preflight는 시점 관찰이지 미래 gas 보증/모든 UNKNOWN 제거가 아니다. 현재 실제 UNKNOWN은 계속 보존한다.
