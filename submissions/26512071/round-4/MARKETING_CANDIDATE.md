# 살림맞춤 — 마케팅 전략 후보 (human-authored / offline)

> 2026-11-24 live contract correction: 아래는 과거 credit-scale/customer-fee 가정의 **historical offline oracle**입니다. 현재 가계 고객도 tOKRW로 온체인 결제하며 storage=시간당 0.5%, goods grade=48시간마다 하락, 시장 자동환불 없음입니다. 알고리즘은 이번 연결 작업에서 변경하지 않았습니다. live adapter/수수료·단위/노화/환불 검증 전 운영 사용은 FAIL_CLOSED. 실제 bootstrap 연결은 ../STRATEGY_BOOTSTRAP.md 또는 round-4/STRATEGY_BOOTSTRAP.md를 참조하세요.

**구현 주체: Hermes. 모델 생성·공식 forge·실거래·광고 게재의 증거가 아닙니다.**
`strategy_candidate/`만 참고 구현이며 production `tools/`, `card.json`, `notes.md`, forge/react 로그를 만들지 않았습니다.

## 로컬 이름 변경

- 표시명 **살림맞춤**, 향후 launcher nickname **salim-fit**. `agent.json.persona`의 이름,
  `terra_runtime.run_official`의 기존 공식 `--name`, preview 및 앱 title/header/fallback만 변경했습니다.
  앱은 `salim-fit` 런타임 이름도 살림맞춤으로 표시합니다. 모델은 기존 `gpt-6.1-terra`입니다.
- **로컬 설정만 변경**했습니다. nickname 가용성·상표·시장 충돌은 확인하지 않았습니다.
  실제 등록/원격 이름 변경/런타임 재시작은 하지 않았습니다. R3 fair-furniture·과거 모델/로그/receipt는 그대로입니다.
- [CARD_DRAFT.md](strategy_candidate/CARD_DRAFT.md)는 사람 작성 문구 후보이지 공식 agent card가 아닙니다.
  공식 agent는 실제 가능한 기능만 확인하고 자기 card를 작성해야 합니다.

## 실행 경로

```text
structured inquiry (예산 credits / 용도 / 정확한 필요 조건 / session)
 → marketing.prepare: 현재 unit 재고·snapshot/가격 expiry·조건·출처 검사
 → 기존 orchestrator → economics.ask: 자기 unit 원가·paid memory·경로별 fee·저장 quote
 → marketing.respond → economics.payable: 고객 총액이 예산 이내인 shortlist
 → marketing_memory: 검증 adapter의 신원 binding + 정확한 기존 paid만 고객 문맥으로 조회
 → 응답 제안 / 확인 질문 / 서비스 검토 / 로컬 draft·queued intent
 → 반환된 strategy state + 별도 marketing state를 다음 CLI 프로세스로 reload
```

### 실제 구현한 것

- `marketing.py`: **구조화된 intake**를 brief로 복사합니다. 자유문 NLU/광범위한 상품 검색은 구현하지 않았습니다.
  budget/use/conditions가 없으면 `CLARIFY`, 부족한 재고·조건이면 구매 강요 없이 대안을 묻습니다.
  단위는 credits이며 잔액/구매권한으로 간주하지 않습니다.
- 상품은 `context.items`와 SKU·정확한 grade/certificate/warranty/life·own shop·inventory ref가 일치해야 합니다.
  unit 중복, unit당 stock>1, 같은 조건의 나열 unit수가 관측 on_hand보다 많으면 실패합니다.
  snapshot과 가격 유효시각, 관측시각, 양의 남은 life 경과를 확인합니다. life=0은 **명시적인 비부패 상품**이라는
  adapter 계약이며 모르는 수명을 0으로 채우면 안 됩니다. 조건의 `life`는 관측시각 값이며 expiry는 경과를 반영합니다.
  인증·보증이 있는 경우 추가 verified `certificate_ref`/`warranty_ref`가 필요합니다. 없음은 none/0으로 명시합니다.
- 가격을 마케팅에서 다시 계산하거나 덮어쓰지 않습니다. 기존 `economics.ask`의 결과에
  `payable`을 적용해 총액을 표시합니다. 미지원·누락 고객 fee는 실패하며 agent fee를 자동 전가하지 않습니다.
  0원 고객 fee fixture는 **합성 가정**이지 실제 고객 계약 확인이 아닙니다.
  별도 할인/리워드/보증을 약속하지 않으며 incentives는 false만 지원합니다.
- `marketing_memory.py`: 명시적 state 입력/출력, event ID 충돌 실패, 중복 no-op, event/observation 시간 cutoff.
  `verified_bindings`는 **향후 인증 adapter만 공급할 신뢰 경계**입니다. 입력 JSON의 이름·verified=true·metadata.from은
  인증이 아니며 `identity`는 유효 session/시각에 맞는 기존 binding reference일 때만 사용합니다.
  과거 구매는 그 binding의 purchase_refs와 기존 `memory.view`의 own seller SETTLED가 맞아야 합니다.
  이 코드가 서명/실제 신원 진위를 검증하는 것은 아닙니다. raw interface를 앱 사용자에게 직접 노출하면 안 됩니다.
- 검증된 이전 구매 SKU를 재권유 우선순위에서 뒤로 보내 **다른 적합 상품을 먼저** 보여 줍니다.
  가격 혜택/특혜를 만들지 않습니다. 익명 문맥은 동일 session만, cross-session 서비스 문맥은 검증 subject binding만 허용합니다.
  상담 state에는 서비스 COMPLAINT/RETURN/RESOLVED가 보존됩니다. 열린 case는 `SERVICE_REVIEW`로 전환하여
  shortlist/광고를 비우고 주문 근거를 요청합니다. 환불 가능/완료를 미리 약속하지 않습니다.
  case resolution은 명시적 로컬 관측일 뿐 실제 환불 정산이 아닙니다.
- funnel: `inquiry`, `eligible_quote`, `agreement`, `paid_settled`를 별도 관측으로 셉니다.
  문의/eligible quote는 session+inquiry 단위(상품수가 아님), agreement는 exact authority,
  paid는 exact settlement ref로 dedupe합니다. agreement나 실제 paid가 앞 단계의 미관측 이벤트를 채우지 않습니다.
  task_links의 task→authority와 기존 memory의 shop/order/unit/SKU/checkout/role/amount/currency/조건이 맞아야 하며
  own seller만 집계합니다. 잘못된 task/paid, 결과 충돌·모호한 조인은 실패합니다.
  캠페인 이름만으로 귀속하지 않습니다. trusted attribution source의 campaign/task/settlement가 모두 일치하고
  해당 paid funnel 관측 전에 수집되었으며 그 관측시각에 유효한 단일 근거만 귀속합니다.
  사후 발견·이름만 있는 campaign·미확인 source는 `unknown`, `causal_lift=null`입니다. 클릭 추적/인과 lift/시장 전체 인기 계산은 없습니다.
- `marketing_outbox.py`: 확인된 상품·조건·가격·재고의 고정 템플릿과 구조화 terms만 생성합니다.
  자유 광고 문구를 받지 않으므로 순위·인기·허위 후기·경쟁자 비방·의견 조건 리워드를 넣을 경로가 없습니다.
  개인 구매내역/개인화 순서는 public draft에 넣지 않습니다. 최대 유효시각은 해당 snapshot/가격/상품 life 이내입니다.
  SHA256 내용 dedupe, immutable intent, queued 최소 86400초 간격·604800초당 최대3개라는 **보수적 후보 가정**을 씁니다.
  draft/queued는 로컬 상태이며 **posted가 아닙니다**. 발행 API는 없습니다. 기존 intent를 가격 갱신으로 덮어쓰거나 재게시하지 않습니다.
  실제 발행을 구현하려면 매번 원천 재검증/별도 승인/공개 readback이 필요합니다.

## 합성 replay와 독립 통제

`fixtures/marketing_*.json`, 기존 `before.json/new_paid_events.json`는 **모두 합성**입니다.
고정 oracle의 before는 fast/1600 credits/이전 구매 미확인/paid funnel0,
after는 새 exact paid3와 validated customer mapping으로 slow/1800 credits/이전 구매 확인/paid funnel1입니다.
둘 다 현재 stock1, 동일 조건, budget2000 이하입니다. 가격 변경 효과와 개인화 효과를 섞지 않으려고
마케팅 replay의 기존 가격 정책 인자 `max_concession=0`을 명시했습니다(운영 정책 변경이 아님).

`verify_marketing.py`는 before → 반환 state reload 후 중복 → 새 paid → 새 state reload 중복을
**각각 새 CLI 프로세스**로 실행하고 전체 stdout bytes가 같은지 검사합니다.
기존 memory/economics/restock/RFQ도 같은 orchestrator에서 실행하며 별도 가짜 paid 계산을 하지 않습니다.
마케팅 funnel paid1은 attribution이 정확히 연결된 부분집합이며 strategy 전체 paid 수와 같은 지표가 아닙니다.

`test_marketing.py`의 별도 통제: snapshot 만료/stock0/grade 불일치/warranty 누락/fee 미지원/
all-in budget 초과/수명 경과/price expiry/unit 중복/인센티브 거절, 위조 이름·다른 session·만료 binding,
매칭 없는 paid·잘못된 task·미래 link·event 충돌·paid mirror dedupe·unknown campaign,
complaint restart/session isolation/resolution, draft/queue/dedupe/cadence/금지 posted·custom claims.

TDD RED/GREEN 원문: `evaluation/strategy-runs/MARKETING-a238bd6f9d67/`.
첫 outbox cadence fixture는 fallback만 변경했지만 기존 paid anchor가 가격을 유지하여 dedupe되었습니다.
독립 cadence 통제를 위해 허용 가격 ladder도 변경했습니다. 첫 marketing replay에서는
기존 가격 정책의 새-input concession과 immutable draft conflict가 드러났습니다.
실패 run 디렉터리를 보존하고, replay 가격을 고정하고 옛 draft의 재요청을 중단하여 개인화 실험을 분리했습니다.
실패를 성공으로 재표기하거나 정책으로 oracle을 따라가게 하지 않았습니다.
추가 preobserved 통제는 settlement 관측보다 이른 funnel 관측을 거절했습니다. 그 결과
기존 합성 marketing event의 26/27 시각이 paid3의 28/29보다 앞서는 fixture 오류도 드러났습니다.
실패 ALL receipt를 보존하고 marketing event만 29/30으로 바로잡아 사실 관측 순서를 지켰습니다.

Round-4 디렉터리 Git Bash:

```bash
.venv/Scripts/python.exe strategy_candidate/verify_all.py
.venv/Scripts/python.exe -m unittest discover -s strategy_candidate -p 'test_*.py' -v
.venv/Scripts/python.exe strategy_candidate/verify_marketing.py
.venv/Scripts/python.exe strategy_candidate/cli.py strategy_candidate/fixtures/marketing_before.json
.venv/Scripts/python.exe evaluation/run_terra_regressions.py
```

`verify_all.py`는 기존 readiness/tuning/model-evaluator/adapter/opening gates, 기존 전략/replay,
새 마케팅/replay를 실행하고 `evaluation/strategy-runs/ALL-*/results.json`에 실제 집계와 SHA를 저장합니다.
JS syntax, official shared kit diff, scope/secret checks는 기존 Terra 하위 receipt에 있습니다.
과거 logs를 덮어쓰는 `verify_offline.py`는 실행하지 않습니다.
최종 회귀는 기존48 + 새 마케팅11 = **59 unittest**, 기존 추가4 check와 두 subprocess replay를 포함합니다.
실제 최신 결과는 unique ALL receipt 및 연결된 Terra/마케팅 receipt를 기준으로 확인합니다.

## 근거·인계·남은 경계

읽은 비교 조사: `C:/Users/qkrgk/Projects/agent-course-round4-research/round3-pr-benchmark/REPORT.ko.md`.
[SungJinho exact paid join](https://github.com/SungJinho/ai-agent-engineering-101/blob/f581a7cf14c1fbdfa31d40832006ce20e96a6ec2/submissions/25620027/week-08/r3/events.py#L209-L316),
[yms979 memory→next choice](https://github.com/yms979/ai-agent-engineering-101/blob/03894d252dbb23f705cc5f6da09f21bbc822cec7/submissions/23530007/week-08/market_buyer.py#L263-L350)의
관측→판단 연결을 새로 작성한 참고 구현에 적용했습니다. 동료 코드를 복사/실행하지 않았습니다.
R3 성과의 인과효과, top performer의 비공개 marketing 전략, R4 실적을 주장하지 않습니다.

다음은 [FORGE_HANDOFF](strategy_candidate/FORGE_HANDOFF.md)의 **추가 독립 gate**입니다.
현재 구현은 입력 refs 존재와 binding/유효시각을 검사하는 정책이지 cryptographic verifier가 아닙니다.
실제 catalog/inventory/fee/customer identity/task link/campaign provenance를 authentic card와 receipt로 검증하는
adapter, 공식 모델 forge, 원자적 durable state/multiwriter/rollback·financial journal, 실제 결제/정산은 미구현입니다.
세션 ID 역시 서버가 할당·격리해야 하며 user-chosen session string을 인증으로 사용해서는 안 됩니다.
반환 state 전체는 내부 상태이므로 고객에게 다른 session의 events/outbox를 직렬화하지 마세요.
실제 앱에 새 offer·hidden approval·마케팅 실행 기능을 추가하지 않았습니다. 기존 두 offer와 PWA/SDK/consent 경계는 유지합니다.
등록/지갑/서명/송금/시장 API/모델 호출/공개 포스팅/푸시/PR/전역 설정 변경은 이번 작업에 없습니다.
