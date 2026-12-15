# GuardRejected 긴급 진단 — 수정 미완료 / UNKNOWN 유지

## 결론과 실행 경계
- exact `claude-opus-5-5` 실행 확인. CLI `--max-turns 20 --max-budget-usd 3`; 실제 종료 `error_max_turns`, num_turns21(런타임 기록), exit1, 비용 $1.1353772000000002. 모델 대체/재실행 없음. Opus가 금융 core 패치를 완료하지 못했으므로 수정 완료/배포 준비라고 주장하지 않는다.
- 프로덕션 owner_batch.py/native_transport.py/recurring_trade_guard.py 및 실제 실패 결과 SHA와 대상 DB행은 전후 동일. 금융 호출, 새 quote/pay/sign/JWT, join/Auth, actor 재시작, cron재개, UNKNOWN 소거/예산해제 하지 않았다. public RPC 읽기 eth_getTransactionCount만 Opus가 수행했다.
- Opus 작성 sandbox SDK 경계 테스트는 마지막 traceback 수집 버그로 실패했다. Hermes가 테스트 harness에만 unittest traceback정리/undefined exc 두 오류를 수정했다. 금융 source 수정 아님. 최종 실제 실행10/10 PASS; 별도 owner_batch + hold_run_approved_sdk 회귀45 PASS(StarletteDeprecationWarning 있음).

## 재현된 exact raise / 아직 실사건 확정 아님
`native_transport.py:225-227 BatchLedger.sign`:
`GuardRejected: batch signer: value + gas x max fee 14915410000000000000 above reserved 13994000000000000000`

실제 readonly DB binding을 복제해 실제 SDK `agent_kit.Signer.do:245 -> maroo.pay:124-132 -> gas_budget_guard._ScopedAccount -> BatchLedger.sign`을 ephemeral wallet/FakeRPC로 실행했다. quote q-345dbe2c10622bae, 원금13894000000000000000, to/data binding과 reserve13994000000000000000은 실제 행과 동일하다. max_gas_wei100000000000000000은 실제 승인/행 그대로다. FakeRPC gas estimate94575, padded113490, gasPrice9000000000000은 **이 실패 당시 RPC 캡처가 아니라 과거 실제 intents id1/id2 gas113490/max_fee9000000000000에서 가져온 조건**이다. 따라서 이 숫자의 exact raise는 sandbox 확정이며 실패 당시 메시지를 복구한 것처럼 말할 수 없다. 실제 wrapper에는 GuardRejected class만 남았다. 실제 당시 gas 입력/완전한 authenticated quote 원문/actor exact exception stack은 아직 확보하지 못했다.

기존 mock의 estimate21000/gasPrice1000000000은 같은 reserve를 통과한다. live-history gas 조건은 거부된다. fixture에서 reserve2e18로 바꾸면 실제 SDK 서명/FakeRPC 방송/receipt 경로를 통과하지만 이는 **조건 대조군일 뿐 승인된 수정이 아니다**. 원래 gas guard를 늘리는 패치는 하지 않았다.

추가로 실제 lower-case binding 주소를 sign payload에도 그대로 쓰는 fixture는 underlying eth_account TypeError를 일으킨다. checksum 주소 대조군은 통과한다. 이 latent 이슈는 intent기록 후 발생하여 intents1을 남기므로 실제 intents0인 이번 failure와 다르다. 이것도 core미수정 상태다.

## 서명·방송 read-only 증거 및 한계
- 실제 batch_units id1 `presign`, address native:shop, chain0, nonce presign:q-345dbe2c10622bae, signed_hashNULL. batch_tx_intents0/batch_outcomes0/batch_hold_receipts0. 전후 동일.
- source 순서: BatchLedger.sign normalize203; quote/reserve 검사207-227; intent insert228-233; actual identity update235-236; commit237; underlying signature247; signedhash255-259. maroo.pay는 sign이 반환된 뒤132에서 eth_sendRawTransaction을 호출한다.
- 위 sandbox reservation rejection은 intent/sign/broadcast 이전이며 zero intent와 zero FakeRPC broadcasts를 검증했다. **실사건의 active cached source/실패 당시 RPC 입력 전체가 아직 묶이지 않았으므로 단지 DB가 비었다는 이유로 실서명/방송 부재를 절대 확정하지 않는다.**
- public RPC 관찰: address 0x8677be9b47622ab64B74c25F56bac5777F2A0cE2 latest8/pending8. 과거 DB signed nonce6/7과 일치하는 다음 nonce이나, pending8은 해당 결제의 unsigned 또는 무방송 증명도 아니고 private/reorg/drop 위험을 제거하지 못한다. 이번 signedhash가 없어서 exact receipt 조회 대상도 없다.

## 수요 #22670 raw
`CONTINUOUS_BUY_STATE/windows/r4_1796053593/WINDOW_buyers_1796053481752754700.json`에서 직접 추출:
- id22670, role buyer, author 나복희-d419, ts1795801763, round4, owner null, refs[].
- 원문: “지난번에 찾았던 원팩마라탕이 오늘도 재고가 없다네요. 대체품은 괜찮다고 했지만 아쉽긴 하네요. 다음에 들어오면 다시 알아봐야겠어요.”
- buyer role은 원본 필드에 있다. 확정 주문/수량/가격/grade/minlife 조건은 없다. 재입고 시 재검토하는 약한 수요다. 실제 AI도 rationale에서 수량/지불의사 미확인, 1개 inventory estimate로 명시했다. 선택/원본 데이터 변경 없음.
- 실제 quote 원금/quoteid/to/memo는 DB binding으로 확인했으나 goods/storage/fees/unit/cert phase의 전체 원문 검증은 미완료다. 총액13894만으로 세부 fee와 cert를 복원하지 않는다.

## UNKNOWN / reserve 해제 조건
committed31082820000000000000 / remaining68917180000000000000 / unresolved1을 유지한다. 이는 reserve이지 실제 지출/손실 확정이 아니다. 이번 실제 신규구매 paid0(확정 chain증거 없음).
부모만 향후: (1) 해당 active runtime과 pinned/cached source/DB authority 일치, (2) exact 실패 지점의 before-sign 거부 증거와 다른 signer/broadcast 우회 없음, (3) concurrent/inflight 불가 및 exact quote/nonce binding, (4) 별도 append-only reconciliation 설계/부정테스트와 승인 확보 후 해제를 검토해야 한다. 현재 증거만으로 release 불가. reconciliation 적용코드 없음.
다음 core 수정은 actual gas preflight를 admission 이전 fail-closed로 옮기는 방향을 별도 재현/승인하여 검토해야 하나, 지금 gas상한 확대나 새 금융시도는 불가하다. checksum latent source 수정도 별도 exact regression을 기준으로 해야 한다. source가 바뀌면 actor cached bytes/기존 pins와 달라지므로 부모 재승인/별도 activation필수.

## 핵심 artifact
- test_guard_rejected_exact_boundary.py (Opus 작성 + Hermes harness-only correction)
- GUARD_REJECTED_OPUS.stream.jsonl / .stderr.txt (실제 max-turns 실패 receipt 포함)
- GUARD_REJECTED_TESTS_RED_GREEN.txt / PARENT_EXACT_TESTS.txt (실패 보존)
- GUARD_REJECTED_PARENT_EXACT_FINAL.txt (10 PASS; 로그 sent/explorer URL은 전부 ephemeral FakeRPC 트랜잭션)
- GUARD_REJECTED_PARENT_REGRESSIONS.txt (45 PASS)
- GUARD_REJECTED_PARENT_READONLY_BEFORE.json / PARENT_FINAL_VERIFY.json
- GUARD_REJECTED_READONLY_CHAIN.json / DEMAND22670_RAW.json
