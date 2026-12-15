# 공식 forge 인계 계약 — 아직 실행/설치하지 않음

> 2026-11-24 live contract correction: 아래는 과거 credit-scale/customer-fee 가정의 **historical offline oracle**입니다. 현재 가계 고객도 tOKRW로 온체인 결제하며 storage=시간당 0.5%, goods grade=48시간마다 하락, 시장 자동환불 없음입니다. 알고리즘은 이번 연결 작업에서 변경하지 않았습니다. live adapter/수수료·단위/노화/환불 검증 전 운영 사용은 FAIL_CLOSED. 실제 bootstrap 연결은 ../STRATEGY_BOOTSTRAP.md 또는 round-4/STRATEGY_BOOTSTRAP.md를 참조하세요.

**사람 작성 reference/oracle입니다. `tools/`에 복사하거나 forge 이력을 꾸미지 마세요.**
`fixtures/`는 모두 고정 합성 입력이며 진짜 시장 관측이 아닙니다. `notes.md` 자동 소비나
새 bootstrap 파일의 자동 소비를 가정하지 않습니다. 이 문서는 사람/평가자가 모델에게
명시적으로 제공할 handoff이며 현재 production context를 변경하지 않았습니다.

## 1. 최소 경로

1. 실제 official Mind에서 `listing/read_tool`로 재사용 여부를 확인합니다. 정책 도구는
   network/identity/wallet/exec 없이 먼저 만들고 실제 카드 읽기·원장 adapter와 분리합니다.
2. 모델이 `forge_tool`의 `name, description, permission, logic, test`를 직접 작성합니다.
   공식 `logic.py` 인터페이스는 `run(args, kit) -> JSON`, 시험은 `test(run, kit)`입니다.
   순수 정책의 permission은 `{}`부터 시작하며 결제 권한을 추가할 이유가 없습니다.
   파일 기억이 필요하면 테스트한 한 state 경로만 `permission.write`로 요청해야 합니다.
   실제 money journal은 이 reference를 rename한 것으로 대체할 수 없습니다.
3. 모델에게 이 reference의 목적/JSON 계약/합성 사례를 설명하되, 복사본을 사람이 설치하지 않습니다.
   공식 `Toolbox.forge → forge_runner → load/call` 경로와 실패 observation→같은 이름 수정→
   reload/reuse 기록을 보존합니다. 평가 시에는 절대경로 sandbox root와 NoSigner/빈 tokens를 사용합니다.
   `Wallet.load`, kit `tools` subcommand, registration, pay가 없어도 정책 검증은 가능합니다.
4. model-authored self-test가 통과해도 아래 **외부 oracle**를 별도로 실행합니다. tool이 모두 reject하면
   negative test는 통과할 수 있으므로 정상 positive fixture를 반드시 먼저 통과해야 합니다.
5. 평가 산출물/모델 raw forge payload·usage·returned model·source hashes는 unique `evaluation/`
   하위에 보존합니다. human reference, model-generated candidate, 실제 official forge 및 live 사용을
   서로 다른 상태로 기록합니다. 현재 이 구현의 official model-forge 상태는 **NOT_RUN**입니다.

## 2. 경계 JSON 계약

이 버전은 별도 dependency 없는 Python stdlib의 JSON 값만 사용합니다.
전체 예제는 `fixtures/before.json`, 새 사실은 `fixtures/new_paid_events.json`입니다.

```text
request.schema = strategy-request-v1
request.state = {schema: strategy-state-v1, evidence: [normalized event], quotes: {quote_id: saved state}}
request.events = [new normalized event]                # duplicate allowed, conflict forbidden
request.context = {as_of, own_shop, window, coverage, cutoff, cash,
 cash_source, cash_observed_time, other_commitments, exploration_units, max_units, items}
request.pricing = [{quote_id, shop, unit, sku, conditions, cost, schedule, path,
 prices, fallback, offer, max_concession}]
request.rfq = null OR {need: {sku, conditions, quantity: 1}, deadline, quotes: [...]}

response.schema = strategy-response-v1
response.policy_version = offline-candidate/1
response.status = PROPOSAL_ONLY OR FAIL_CLOSED
response.purchase_authorized = false
response.side_effects = []
response.state = next state (success only)
response.pricing / rfq / restock / source_refs / n / window = explained proposals
```

상태 initialization은 호출자가 **정말 새 평가환경일 때만** 명시적으로 빈 객체를 공급합니다.
기존 파일 누락/오염을 초기화로 바꿔서는 안 됩니다. 동일 input/state/evidence의 canonical
JSON 출력이 byte-stable이어야 합니다. returned `state`를 저장한 다음 새 인스턴스로 재실행하여
중복 ingest 후 전체 출력이 같은지도 검사합니다. 시계/랜덤/현재 디렉터리/환경/키를 정책에서 읽지 않습니다.

normalized event 필수 필드:

```text
source_ref, event_time, observed_time,
shop, order, sku, unit, checkout_hash, role, amount, currency,
conditions: {grade, certificate, warranty, life},
status, binding_ref, settlement_ref, reserved_total, genuinely_inflight
```

- 금액/수수료는 정수 credits, 시간·warranty·life는 seconds입니다. `certificate='none'`는
  부재가 명시적으로 관측된 값이지 인증 진위의 증명이 아닙니다. 정보가 모르면 채우지 말고 unsupported 처리합니다.
- 새 카드가 unit/checkout을 제공하지 않으면 `fixture`나 추측값으로 대체하지 않습니다.
  binding이 약한 지급은 이 강한 oracle의 SETTLED로 승격할 수 없으며 별도 schema/gate가 필요합니다.
- `binding_ref`는 입력에 이미 있는 AGREED/PAYMENT_PENDING/UNKNOWN의 source_ref입니다.
  SETTLED는 같은 shop/order/SKU/unit/checkout/role/amount/currency/conditions여야 합니다.
- 이 reference는 **normalized evidence adapter를 위한 정책 계약**이며 실제 R4 API가 이 JSON을
  반환한다고 주장하지 않습니다. 실제 tx_hash/fee_tx_hash/정산 ref/서명은 authentic raw evidence와
  adapter mapping으로 별도 검증·보존해야 합니다. 현재 fixture ID는 그 대체 증명이 아닙니다.
- 기억 TTL로 PAYMENT_PENDING/UNKNOWN 부채를 없애지 않습니다. 수집 지연·실패·원장 부재도 실패/해제 증거가 아닙니다.
- `genuinely_inflight`는 단순 pending의 동의어가 아닙니다. 해당 공급의 실제 미이행 주문/배송 증거가
  있어야 adapter가 true로 표시합니다. 공급된 unit이 이미 on-hand면 동시에 true로 세지 않습니다.

## 3. 독립 acceptance

`fixtures/oracle.json`의 숫자/의미를 모델 출력으로 다시 생성하지 않습니다.
별도 평가자는 `verify_replay.py`처럼 모델 tool의 출력에 아래 검사들을 적용해야 합니다.
기존 검증기는 reference CLI를 대상으로 하므로 **모델 tool 검증 완료라고 재사용 표시하면 안 됩니다**.
모델 tool을 실제 `Toolbox.call(name, args)`로 호출하는 새 평가 adapter가 필요합니다.

- positive before: paid=2/inquiry=20, pending mirror는 한 건, future-observed paid 미반영,
  fast target=2/qty=0, slow qty=0, reserved=2440, compatible B payable=1220, ask=1600.
- exact binding settlement만 paid. wrong shop/order/unit/checkout/조건/금액, source 내용충돌,
  truncate/corrupt/duplicate JSON key는 fail closed. 동일 settlement mirror는 한 건.
- pending→unknown→timeout/refused/늦은 pending에도 unknown과 금전부채 유지.
- event_time 또는 observed_time이 미래인 paid는 다음 결정에 누출하지 않음.
- after: 새 지급 fixture 2 unit으로 fast target=4/qty=2, slow 여전히 0, 제안지출=2440.
- 정상 stdout의 restart/dedupe bytes와 after-duplicate bytes 각각 일치.
- 기존 quote는 더 높은 시세/fallback이 와도 오르지 않음, 같은 입력 retry는 추가 할인 없음,
  한 번의 concession은 명시한 크기 이내, 수수료 후 자기 비용 미만으로 내려가지 않음.
- 동일 merchant alias를 여러 독립 상점으로 세지 않음. 다른 조건 싼 quote 제외,
  동률 deterministic, deadline 이후 선택 안 함. missing customer fee는 agent fee로 대체하지 않음.

## 4. 마케팅 추가 인계 (human-authored, official forge NOT_RUN)

[MARKETING_CANDIDATE.md](../MARKETING_CANDIDATE.md)의 optional request.marketing 계약과
`fixtures/marketing_before.json`, `marketing_new_event.json`, `marketing_oracle.json`을 별도 oracle로 제공합니다.
response.marketing.state를 request.marketing.state로, response.state를 request.state로 reload합니다.
기존 strategy-state-v1의 키는 바꾸지 않았습니다. 두 state를 함께 보존해야 합니다.

- inventory/customer fee/신원/task/campaign 입력은 미래 trusted adapter 전용입니다. metadata.from·이름·verified=true를
  allowlist로 변환하지 않습니다. session은 서버가 배정/격리하고 전체 내부 state를 고객에게 반환하지 않습니다.
- 검증된 exact own paid 구매 memory가 fast→slow 추천을 바꾸는 고정 합성 replay를 통과해야 합니다.
  신원 위조·다른 세션·만료 binding에는 구매내역/혜택을 노출하지 않습니다.
- 재고0·만료·조건/fee/예산 불일치에는 제안하지 않고, complaint/return은 service 경로로 보내 upsell하지 않습니다.
- inquiry/eligible quote/agreement/paid_settled 구분·exact task/authority/settlement join·중복/unknown attribution을 검사합니다.
  발행 draft/queued는 posted가 아닙니다. 허위 후기/리뷰 조작/의견별 보상/경쟁자 비방/스팸·임의 할인은 금지합니다.
- 카드 초안은 `CARD_DRAFT.md`이며 production card.json을 사람이 쓰지 않습니다. 가격/재고는 공식 도구로 재확인해야 합니다.
- 이 reference를 tools/에 설치하거나 model-authored로 이름 바꾸지 않습니다. 실제 forge/receipt/chain/live gates는 별도입니다.

## 5. 모델 이후에도 남는 gate

공식 카드의 실제 method/auth/schema/fee rounding/gas/current balance 정의를 읽고 adapter mapping을
만들어야 합니다. 실제 chain/authentic receipt 검증, durably recorded intent·multiwriter·rollback·
exact payment/settlement reconciliation 및 사용자 live 범위는 **미검증**입니다.
테스트 fixture 통과는 live 권한·실제 final credits 증가·상위권 정책 복제 성공을 의미하지 않습니다.
모델이 만든 코드가 외부 oracle을 통과한 후에도 사람이 만든 이 source를 agent-generated로 바꾸어 부르지 마세요.
