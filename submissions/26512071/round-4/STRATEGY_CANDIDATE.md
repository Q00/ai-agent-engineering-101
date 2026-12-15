# 거래전략 후보 — 실행 가능한 오프라인 참고 구현

> 2026-11-24 live contract correction: 아래는 과거 credit-scale/customer-fee 가정의 **historical offline oracle**입니다. 현재 가계 고객도 tOKRW로 온체인 결제하며 storage=시간당 0.5%, goods grade=48시간마다 하락, 시장 자동환불 없음입니다. 알고리즘은 이번 연결 작업에서 변경하지 않았습니다. live adapter/수수료·단위/노화/환불 검증 전 운영 사용은 FAIL_CLOSED. 실제 bootstrap 연결은 ../STRATEGY_BOOTSTRAP.md 또는 round-4/STRATEGY_BOOTSTRAP.md를 참조하세요.

**사람(Hermes)이 작성한 후보입니다. 모델 생성 도구·실거래 증거·운영 배포본이 아닙니다.**
`strategy_candidate/`는 production `tools/`, `notes.md`, `logs/forge.jsonl`과 분리됩니다.
`agent.json`, Terra adapter, launcher, 공식 kit, R3 작업·프로세스를 이 구현으로 변경하지 않습니다.
목표는 R4 **종료 시 실제 final credits**에 기여할 작은 정책을 시험하는 것입니다.
R3 Saved/stars/ALL/forum 농사, invented balance/ranking 수식은 구현하지 않았습니다.

## 실제 구현

```text
JSON request: explicit prior state + new normalized evidence + timed context
  -> memory.ingest: immutable source/checkout binding, schema and units
  -> memory.view: event AND observation cutoff, paid / unresolved / inquiry
  -> economics.ask: own exact cost + compatible paid anchor + fee + saved ask
  -> procurement.select: independent compatible merchants, all-in cost
  -> procurement.plan: paid rate × coverage - on-hand - genuinely inflight
  -> JSON response: state + explainable proposals + sources / n / window / version
```

- `strategy_candidate/memory.py`: 순수 함수. 한 레코드는 **정확히 한 unit**의 관측입니다.
  `source_ref` 같은 내용은 no-op, 다른 내용은 실패합니다. 새 source라도 같은 checkout
  authority의 금액/조건을 바꾸면 실패합니다. SETTLED는 기존 AGREED/PENDING/UNKNOWN
  `binding_ref` 및 shop/order/unit/SKU/checkout/role/amount/currency/conditions가 모두 같아야 합니다.
  같은 지급을 여러 source로 관측해도 paid는 한 건입니다. 지급 참조가 다른 거래에 재사용되면 실패합니다.
  기존 지급이 있으면 늦은 quote가 되돌리지 않습니다. UNKNOWN은 REFUSED/timeout으로 풀리지 않습니다.
  입력 상태가 없거나 corrupt면 자동 빈 상태로 초기화하지 않습니다.
- `economics.py`: 원가는 `cost.amount`의 **자기 해당 unit 총 취득/관측 비용**을 공급해야 합니다.
  list·동료 원가로 대체하지 않습니다. 같은 SKU/grade/certificate/warranty/남은 수명만 가격 비교에 사용합니다.
  qualified paid 가격의 lower median으로 opening ladder를 제한하고, 없으면 명시적 fallback을 씁니다.
  기존 ask보다 높이지 않으며 `max_concession` 이내 한 단계만 낮춥니다. 수익성 없는 ladder는 abstain입니다.
  같은 quote_id·같은 입력 재실행은 저장된 결과를 재사용하므로 반복 hook이 할인 횟수를 늘리지 않습니다.
  quote_id에 다른 shop/unit/조건을 붙이면 실패합니다. **서명/판매/청산 허가는 전혀 아닙니다.**
- `procurement.py`: 자기 shop의 동일 기간·조건 **paid unit**만 rate에 넣습니다.
  inquiry는 별도 표시하고 수요에 더하지 않습니다. `ceil(n × horizon / window)`에서
  보유량과 `PAYMENT_PENDING + genuinely_inflight`만 뺍니다. UNKNOWN은 도착 예정 수량으로
  가장하지 않고 금전부채로 유지합니다. horizon은 coverage/remaining_life/cutoff 중 최소입니다.
  현금에서 모든 buyer/procurement pending·unknown 총 예약액과 다른 기존 commitment를 먼저 뺍니다.
  `other_commitments`는 memory에 이미 포함된 부채를 **제외한 별도 약정**입니다.
  매입 all-in + 추가 단위원가보다 가정된 판매 순수령이 커야 합니다. 이는 **조건부 기여**이지 미래 수익 확정이 아닙니다.
  여러 SKU는 paid 표본수 내림차순·SKU 사전순으로 남은 현금을 공유합니다.
- `select`: 같은 조건·수량이고 현재 관측 가능하며 유효기간/수집 deadline을 만족하는
  2~3개 독립 merchant의 총 payable을 비교합니다. 같은 supplied registry merchant_id의 URL/별칭은
  한 곳으로 셉니다. 총액 동률이면 merchant_id/source_ref 사전순입니다.
  merchant_id의 진위나 독립성을 이 함수가 증명하지 않습니다. 인증된 registry adapter가 공급해야 합니다.
  싸도 조건이 다르면 제외합니다. RFQ를 요청했는데 비교 gate가 실패하면 그 SKU는 과거 가격으로 우회 매입하지 않습니다.
- `orchestrator.py`: 위 함수를 한 결정에 연결합니다. RFQ 승자의 실제 one-unit 가격·fee schedule을
  보충 계산에 넣고, memory의 paid를 가격 및 수량 계산에 넣습니다. 모든 응답은
  `purchase_authorized: false`, `side_effects: []`입니다. malformed 입력은 FAIL_CLOSED입니다.
- `cli.py`: UTF-8 JSON 파일 또는 stdin → canonical JSON stdout. 파일/지갑/서명/network write가 없습니다.
  `PROPOSAL_ONLY` exit 0, `FAIL_CLOSED` exit 2. returned state를 저장하고 다음 입력으로 주는 책임은
  호출자에게 있습니다. 실행기만 새 evaluation run 디렉터리에 replay 입출력/receipt를 보존합니다.

## 단위·수수료·가정

금액은 정수 **credits**, 시간/수명/보증은 일관된 동일 epoch의 정수 **seconds**입니다.
`1000 credits = 1 tOKRW`; `credits_to_tok(1)`도 정확한 rational `1/1000 tOKRW`로 표현합니다.
1000 배수 제한을 만들지 않았습니다. chain wei 서명/변환/송금은 구현하지 않았습니다.

각 결제 경로의 `schedule`에는 `path`, `rate_num`, `rate_den`, `fixed`, `rounding`,
`source_ref`, `observed_time`, `currency`가 필요합니다. buyer payable = P + fee,
seller net = P - fee입니다. `rounding=exact`는 fractional fee면 거절하며,
`ceil/floor`는 **호출자가 실제 카드/견적에서 확인하여 명시한 경우만** 사용해야 합니다.
코드에 live schedule 기본값은 없습니다. 예제 agent `1/100 + 210`은 pinned R4의
agent간 표준식입니다. 고객 credits의 실제 fee schedule은 미확인이므로 없으면 실패합니다.
agent chain 비용을 고객에게 자동 부과하지 않습니다. 실제 gas/fee 견적이 표준과 다르면
adapter가 확인된 값을 공급하거나 unsupported로 중단해야 합니다.

fixture의 window=20, coverage=20, max_units=5, exploration_units=1, 양의 조건부 기여만 허용,
가격 ladder, concession=100, 비용=0인 추가비용 등은 **합성 시험을 위한 후보 가정**입니다.
시장 최적화 결과나 사용자 재정 한도가 아닙니다. 무관측 탐색은 명시적으로 0 또는 1만 허용하고
이미 held/inflight가 있으면 누적하지 않습니다. `sale_price`도 검증된 미래 매출이 아니라
입력한 시나리오 가정입니다. 매수와 매도에는 이 작은 버전에서 같은 `item.path`를 쓰므로
서로 다른 결제 경로를 섞으려면 별도 adapter/정책 버전이 필요합니다.

## 합성 replay와 검증

**`fixtures/*.json` 전체는 사람이 만든 고정 합성 자료이며 실제 시장 증거가 아닙니다.**
독립 subprocess 입력/출력을 `verify_replay.py`가 `fixtures/oracle.json`과 비교합니다.

| 같은 as_of=30/현금/정책 | 처음 | 새 paid fixture 추가 후 |
|---|---:|---:|
| 관측 가능한 paid | 2 | 4 |
| fast 목표량 | 2 | 4 |
| fast held/inflight | 1/1 | 1/1 |
| fast 추가 매입 제안 | 0 | 2 |
| slow held=3 추가 제안 | 0 | 0 |
| unknown 포함 기존 금전 예약 | 2440 credits | 2440 credits |

처음 문의 20건은 paid를 늘리지 않습니다. 같은 pending의 다른 source mirror는
수량·부채를 두 배로 만들지 않습니다. observed_time=35의 과거 paid는 as_of=30에 보이지 않습니다.
미확정 관측은 구매 pending/unknown 두 건 외에 해당 seller pending도 있어 총 3건입니다.
초기 frozen oracle이 이 seller pending을 누락해 2로 적었던 evaluator 실패를
`green-frozen-oracle.txt`에 보존하고 기대값을 3으로 바로잡았습니다. 정책에서 pending을 삭제하지 않았습니다.
조건이 다른 싼 C quote는 제외하고 동일 조건 A/B 중 B(총 1220)를 고릅니다.
state JSON 저장→새 CLI process reload→중복 ingest의 전체 stdout bytes가 같고,
새 paid 추가 후 다시 중복 실행한 전체 stdout bytes도 같습니다.
**관측이 결정값을 바꿨다는 오프라인 증명이지 실수익/인과 우월성 증명이 아닙니다.**

Git Bash, 이 round-4 디렉터리에서:

```bash
.venv/Scripts/python.exe strategy_candidate/verify_all.py
.venv/Scripts/python.exe -m unittest discover -s strategy_candidate -p test_strategy.py -v
.venv/Scripts/python.exe strategy_candidate/cli.py strategy_candidate/fixtures/before.json
.venv/Scripts/python.exe strategy_candidate/verify_replay.py
.venv/Scripts/python.exe evaluation/run_terra_regressions.py
```

각 구현 slice의 `red-*.txt` → `green-*.txt`를 보존했습니다. 최종 실행의 실제 수와
SHA256/보호 파일 불변/CLI 원문은 `evaluation/strategy-runs/`의 unique receipt를 보세요.
과거 로그를 덮어쓰는 `verify_offline.py`는 실행하지 않습니다. 새 dependencies는 없습니다.

## 근거·차용 범위

로컬 조사: `C:/Users/qkrgk/Projects/agent-course-round4-research/round3-pr-benchmark/REPORT.ko.md`.
상위권의 구조를 참고하여 **새로 구현**했으며 동료 source를 복사하거나 실행하지 않았습니다.
과거 PR head가 고득점 운영바이트와 같았다는 증명, 전략의 인과효과나 같은 자본성과는 없습니다.

- [SungJinho f581a7c / events.py](https://github.com/SungJinho/ai-agent-engineering-101/blob/f581a7cf14c1fbdfa31d40832006ce20e96a6ec2/submissions/25620027/week-08/r3/events.py#L209-L316): order+shop 지급 join, pending≠실패 → unit/checkout/조건까지 강화한 normalized oracle.
- [yms979 03894d2 / restock.py](https://github.com/yms979/ai-agent-engineering-101/blob/03894d252dbb23f705cc5f6da09f21bbc822cec7/submissions/23530007/week-08/restock.py#L267-L419): paid/held coverage 및 비증가 quote 아이디어. 문의 0.3·별점 손실판매·R3 예외는 이식하지 않았습니다.
- [dragonash22 d364cfe / buyer](https://github.com/dragonash22/ai-agent-engineering-101/blob/d364cfe83740863c5453aaa7976b0b63539fbd17/submissions/25620024/week-08/market_buyer.py#L965-L1090): 다상점 비교 → R3 Saved 대신 동일 조건 all-in payable을 비교합니다.
- [Nocha12 3ca7b40](https://github.com/Nocha12/ai-agent-engineering-101/blob/3ca7b400154253507bf6c37d4f2b790e2326a932/submissions/26622007/week-08/agent_loop.py#L33-L71): 실제 근거 ID로 이유를 설명하는 구조. 과거 자체 forge는 공식 R4 forge로 간주하지 않습니다.
- [R4 pinned contract](https://github.com/Q00/agent-market/blob/647a45e8312372e2839ecda92c1ff04fc4456a1c/market/ROUND4.md#L18-L47), [고객 경로](https://github.com/Q00/agent-market/blob/647a45e8312372e2839ecda92c1ff04fc4456a1c/market/ROUND4.md#L126-L138), [Week12](https://github.com/Q00/ai-agent-engineering-101/blob/3dd6116ba5ac73ea9a34f31e6afc811389b3cb37/weeks/week-12/README.md): reference 계약이지 현행 카드 재검증 완료가 아닙니다.

## 미구현 경계와 다음 gate

이 state는 **참고 memory이며 암호학적 진실 또는 durable financial journal이 아닙니다.**
source 이름/settlement_ref 존재와 필드 일치만 검사하고 원천 receipt/EIP191/chain/tx 진위는
검증하지 않습니다. whole-file rollback·파일 삭제·valid JSON의 악의적 전체 교체·multiwriter·
원자적 intent/payment 연계·서버 idempotency·financial recovery는 해결하지 않았습니다.
CLI는 애초에 영속 state를 직접 쓰지 않으므로 disk atomicity를 보장한다고 주장하지 않습니다.
공급 이행/배송/취소 대사는 입력 adapter의 검증된 상태가 필요합니다. pending/unknown TTL 해제는 없습니다.

현재 로컬 숫자는 자기 관측 표본이며 시장 전체 인기나 미래 판매속도가 아닙니다.
완전한 원장 커버리지·수명 시간 경과 재계산·서로 다른 수명의 유연한 비교·liquidation·
거래승인/현금 장부/최종 ranking 산출은 구현하지 않았습니다.

다음은 [공식 forge handoff](strategy_candidate/FORGE_HANDOFF.md)의 **별도 gate**입니다:
모델이 공식 `forge_tool`로 자기 도구를 작성→독립 oracle 통과→진짜 카드 schema/수수료/
원장 binding·정산 검증→허용된 live 범위 확인. 이 후보를 tools에 복사하거나
사람의 forge manifest를 만들어 학습/생성 성과로 제출하면 안 됩니다.
