# 환불 심사 후보 — OFFLINE ONLY / 비활성

이 폴더만 새로 작성했다. 실행 중 agent.json/bootstrap/launcher/terra_runtime/.kit/tools/notes/card와 지갑은 변경·읽기·호출하지 않았다. 모델 호출, 서명된 실거래, 송금, 공개 글은 없다. 사람 작성 reference이며 공식 agent forge 결과가 아니다.

공식 근거: https://market.ourolabs.ai/ROUND4.md 를 이 작업에서 재조회했다. broken 기록 후 시장은 자동 환불하지 않는다. 환불은 상점 자신의 별도 송금/결정이다.

## 실행

학생 round-4 디렉터리에서:

```
.venv/Scripts/python.exe strategy_candidate/refunds/test_refunds.py -v
.venv/Scripts/python.exe strategy_candidate/refunds/refund_cli.py
```

CLI는 stdin JSON 하나/stdout JSON 하나. **CLI에는 신뢰 검증기가 연결되지 않으므로 항상 fail closed**(needs_review). `verified:true`, 제공된 공개키, 문자열 함수명 등을 검증 권한으로 취급하지 않는다. 긍정 대조 및 SQLite restart/동시성 경로는 테스트에서 실제 실행한다.

Python 통합 후보는 `Ledger(path).propose(bundle, trusted_verifier)`이다. `evaluate()`는 순수 1차 심사일 뿐이며 중복 방지를 위해 반드시 ledger 경계가 필요하다. 생성자는 시험용 빈 DB 초기화도 수행한다. **이 생성자를 그대로 운영에 배치해서 삭제된 DB를 재생성하면 안 된다.**

## 정책과 증거 경계

- 모든 출력은 `refund_authorized:false`. eligible_proposal은 사람 승인 대상이지 지급 승인이 아니다. 승인 방식/운영 금액 한도는 미정이다. proposal_limit_wei는 외부의 명시적 trusted policy 입력이어야 한다. 테스트의 100/80/60/40은 독립 가상 wei 값이며 사용자 승인 금액·실제 마켓 경제값이 아니다.
- 계약/영수증/성공한 최종 payment proof가 원본 계약 hash 및 shop wallet/payer/order/unit/SKU/amount/currency/chain과 정확히 결합해야 한다. payment tx/from/to/value/calldata hash를 검증한다. calldata 예상값은 요청자가 아니라 **서명된 원본 판매 계약**에서 온다.
- 원래 payer 주소만 refund destination으로 제안한다. claimant의 다른 주소는 거절한다. metadata.from/displayname은 신원이 아니다. 요청 에이전트 인증이 없어도 제3자에게 지급하지 않는다. 서명 키 귀속은 사람의 신원이나 현실의 불량 진실을 보증하지 않는다.
- 당시 실제 약속한 warranty/remedy/기한을 원본에 보존해야 한다. 후보는 verified_defect remedy 한 유형만 처리한다. 다른 약속은 needs_review로 보내며 소급 무보증/일괄 전액환불을 만들지 않는다. 실제 payment settle 시각 이후·warranty 이내의 exact unit/order/payment에 묶인 authentic broken event가 필요하다. 정상 구매 증명만 있고 불량 증거가 없으면 review이지 사기꾼이 아니다.
- compact evidence_context에는 source handles / verified facts / missing proof / policy ID만 담는다. 원문은 immutable evidence 테이블에 보존한다. 대화 전문을 누적 컨텍스트로 쓰지 않는다.

## 검증기 계약 — 반드시 추가 통합 필요

이 폴더의 body/id/sig 및 필드명은 **LOCAL NORMALIZED SCHEMA**이고 meshkit.transaction-event/v1 또는 contract/v1의 공식 필드 선언이 아니다. 다른 워커의 공식 원문/저널 adapter와 연결할 때 원본 바이트/공식 canonicalization과 별도 매핑해야 한다. 서명된 원본을 local JSON으로 다시 serialize하여 공식 서명을 검증하면 안 된다.

`trusted_verifier(kind, envelope) -> True`는 코드에 주입되는 신뢰 의존성이다. claimant가 제공하는 verifier가 아니다. 구현 책임:

1. 계약의 당시 발행 authority와 영수증/시장 broken 발행 authority를 독립적으로 신뢰 고정하고, 원본 bytes의 진짜 서명을 검증한다. source handle은 서명 내 ID 또는 검증기가 검증한 immutable content-address에 결합한다. 누락/미상/잘못된 서명은 fail closed. 스스로 제출한 키로 자기 증명을 허용하지 않는다.
2. payment/refund_chain은 trusted chain ID/contract/asset 및 RPC 또는 독립 증명 경로에서 transaction과 final receipt를 확인한다. exact hash/from/to/value/data 또는 calldata hash, 성공 상태/finality, block/settle 시각을 매핑한다. 서명된 주장의 필드만 보는 것으로 실제 on-chain confirmation을 대체할 수 없다. 체인 재구성/finality 정책은 이 후보에서 구현되지 않았다.
3. refund_intent는 별도로 승인된 상점 authority가 정확한 original payment/contract/proposal/request ID/chain/from/to/value/data와 **사전 계산된 signed tx hash**에 서명한 원본이어야 한다. 송금 전에 durable `record_intent`가 끝나야 한다. 후보는 서명/송금 함수를 갖지 않는다. 임의 receipt만으로 human approval을 추정하지 않는다.

테스트는 cryptography의 실제 Ed25519 검증과 메모리 내 ephemeral test keys를 사용한다. 공식 Maroo 지갑/서명 포맷이 아닌 fixture다. 프로덕션 키를 읽지 않으며 파일로 키를 저장하지 않는다. SHA256은 binding/dedupe용이지 nonrepudiation이 아니다. HMAC/hash만으로 부인방지를 주장하지 않는다. 공개키 authority 검증 및 독립 chain proof가 확보되어도 현실의 불량·사람 신원을 보장하지 않는다.

## 중복/UNKNOWN과 내구성

- SQLite BEGIN IMMEDIATE로 같은 DB writer를 직렬화하고 synchronous=FULL로 commit한다. request ID + 전체 입력 hash replay는 동일 응답; 바뀐 같은 ID는 reject. source handle의 내용 변경은 needs_review이다. JSON/SQLite corruption은 예외로 중단하며 빈 상태로 복구하지 않는다.
- 같은 original payment(chain+tx+shop) 아래 partial proposals의 합은 최초 보존된 eligible net/계약 remedy/policy 최소값 이하로 유지한다. PROPOSED, INTENT, UNKNOWN, CONFIRMED 모두 예약/지급 총량에 영구 포함한다. 신규 policy로 기존 한도를 자동 상향하지 않는다.
- signed intent는 immutable, 다른 tx로 재발급 불가. timeout은 UNKNOWN. 늦은 failed 관찰도 UNKNOWN을 해제하지 않는다. TTL/원장 미발견/재시작으로 환불을 재시도하지 않는다. exact 성공 chain proof만 CONFIRMED로 승격한다. confirmed는 실패 관찰로 후퇴하지 않는다.
- 보수적으로 실패 예약 해제는 구현하지 않았다. 운영에서 해제하려면 별도 승인된 exact noncommit/revocation proof 설계가 필요하다. 기존 과거 환불을 이 DB에 반영하는 migration/기준점도 운영 통합 전 필요하다.
- 테스트는 12개 요청을 6개 로컬 thread/독립 SQLite connection에서 경합시킨다. 프로세스 강제 종료/전원 장애, 임의 SQLite 변조 및 전체 DB rollback, DB 삭제·복원, 다른 장비와의 동시 운영은 검증하지 않았다. append-only는 이 코드의 SQL write 규칙이지 관리자 변조 방지 보장이 아니다. 외부 anchored head/backup/activation marker 없이 운영용 antirollback이라고 부르면 안 된다.

## 다음 단계 (자동 환불은 여전히 OFF)

공식 receipt/contract/journal mapping → pinned signature 및 chain verifier와 captured-real-proof 회귀 테스트 → 기존 환불·미결 authority migration → 사용자 승인 정책/금액 범위 결정 → 공식 agent forge로 실행 도구 생성/독립 검사 → parent의 별도 승인된 활성화. live 정책에 이 코드를 복사하지 말 것.
