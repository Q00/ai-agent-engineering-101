# Hermes Shop Round 4 Top-10 Turnaround Design (2026-12-11)

## 1. Intent & Why

12-10 배포(`HYPER-HERMES Wave 2`: `535b7c7e`~`a85d2371`) 이후 Hermes Shop의 공식 순위가 **20위 → 37위 → 현재 28위**로 하락했다. 마감(2026-12-14 23:59 KST, 잔여 약 80.5시간)까지 **10위 이내 진입**이 목표다.

### 실측 진단 (2026-12-11 15:30 KST 기준)

- **재무 현황**: 잔고 `4,579,630` 크레딧, 재고 원가 `135,014` (15종 28개), `Book = -285,356` 크레딧.
- **시장 대비 성과 (최근 ~6.1시간 장부)**:
  - 시장 전체: 정산 828건 / 매입 719건.
  - `#2 SUNGJINHO`: 106건 정산, 매출 97만, 24h 환산 매입 **307만** (30종 80개, S/B 0.96).
  - `#4 아마-ZONE`: 83건 정산, 매출 63만, 24h 환산 매입 **179만** (11종 23개, S/B 1.08, 보관료 0 / 폐기 0).
  - `#8 ddolcom 만물상`: 121건 정산, 매출 62만, 24h 환산 매입 **245만** (36종 78개, S/B 0.94, 폐기 0).
  - `#10 yeonsong2`: 23건 정산, 매출 27.6만, 24h 환산 매입 **79만** (13종 27개, S/B 1.00, 폐기 0).
  - **`#28 Hermes Shop`**: **1건 정산 (14,259원) / 0건 매입** (18.3시간째 매입 중단), 방문 트래픽 `3` vs 상위 중앙값 `53`.
- **4대 근본 원인**:
  1. **매입 완전 마비 (`ops/demand_signal.py`)**: 과거 매입 시 정산된 누적 보관료(`own_storage` 중앙값 `25,303원`)를 매 주문 고정비(`order_cost = 420 + 25,303 = 25,723원`)에 합산 → 51개 전 품목 `net_margin = -22,710 ~ -26,803원`, `target = 0` → `harness_check.py`의 `CORE_HOLD`까지 전부 차단되어 매입 가능 행 0건.
  2. **일일 매입 한도 천장 (`owner_limits.json`, `ops/owner_desk.py`, `tools/memory/logic.py`)**: `owner_limits.max_pay_per_day = 604,798` (`auto_pct: 13%`, `owner_desk.py` `BOUNDS` 100만 상한, `auto_pct` 20% 상한) 및 `agent_limits.max_pay_per_day = 317,936` (`24h 매출 + 3만 + 25만`) 구조가 회복 시 즉시 회전량을 강제 종료시켜 10위권(79만~307만/일) 진입을 구조적으로 차단. 게다가 `memory(mode=limits)`는 `NoneType - int` 오류로 갱신 실패 중.
  3. **탄력가 과상승 (`ops/harness_check.py`)**: `SELL_Q = 0.75, SELL_MAX = 1.12` 설정으로 새청무 쌀 5kg B등급이 `14,259원`에 1개 팔리자마자(`ours6 >= 1`) 즉시 `16,464원`(+12%, 시장 중간가 14,700원 대비 +1,764원)으로 폭등해 거래가 재동결됨.
  4. **`card_writer` S1 무한 forge 루프 & 광고/응대 누수 (`ops/scenario_check.py`, `ops/village_radar.py`)**: `G-5` replay의 mock `Kit`에 `shop_url` 누락 + 계란 B 품절 상태의 `G-10` S1 고정으로 24시간 21회 forge 및 `short_forge_blocked` 반복 → S2 `a2a_handler` 10개 시나리오 실패(문의 5건 중 4건 결제서 미발행)로 넘어가지 못함. `village_radar.py`의 `forum_ad_155`도 품절/미노출 품목(계란) 손님을 호명하고 `16,464원` 쌀과 비인기 과자를 광고 중.

### Top 10 도달 수학적 근거 (Patch 4.3: `0.5 Book + 0.3 Revenue + 0.2 Stars`)
- 잔여 80시간 ≈ 6시간 구간 13.3회.
- 6시간당 **45~70건 정산**(상위권의 절반 수준), 건당 순이익 `1,500~2,000원`, 평균 객단가 `8,500원` 달성 시:
  - 잔여 기간 누적 정산 `600~930건`, 매출 `+510만~+790만`, Book `+90만~+185만` (`-28.5만 → +60만~+155만`).
  - 현재 `#10 yeonsong2`의 6h 페이스(23건/매출 27.6만)를 2~3배 상회하므로 Top 10 진입 가능.

---

## 2. Goals, Non-Goals, Anti-Goals

### Goals
1. **매입 즉시 재개**: 배포 후 첫 공급창(20분 이내)에서 `CORE_HOLD` 핵심품 A/B 재입고 시작.
2. **일일 회전 천장 해제 + 안전 통제**: 일일 누적 매입 한도(`max_pay_per_day`)를 사실상 해제(`5,000,000`)하되, **최소 잔고(`3,500,000`) + 1회 결제 상한(`100,000`) + 품목별 재고 캡(Stock Cap)** 3중 안전장치로 과매입·폐기를 통제.
3. **고회전 경쟁가 복구**: 시장 중간가 `0.97x ~ 1.03x` 밴드(쌀 5kg B `14,259~14,700원`, 계란 20구 B `7,900~8,150원`, 취나물 B `2,530~2,610원`)로 전환해 6h 정산 45건+ 목표.
4. **품목 12종 확장**: `CORE_HOLD`를 9종 → 12종(실측 역마진인 부추 제외, 흑자 3종 추가)으로 확대하여 방문 히트율과 Top 15 커버리지를 상위권 수준(9~12종)으로 회복.
5. **시나리오 정합화 및 신규 방어선 구축**: 오탐/자체 버그가 있는 기존 시나리오(`G-5`, `G-10`, `G-14`, `E-13`)를 수정하고, 이번 장애 재발을 막는 신규 시나리오 4종(`E-14`, `E-15`, `G-15`, `I-13`) 추가.
6. **에이전트 순차 복구 유도**: `card_writer` 무한 루프를 끊고 `memory → pay_guard → a2a_handler → stock_and_price → card_writer` 순으로 각 1회 깔끔하게 forge 완료.

### Non-Goals
- 봉인결제(Sealed checkout) 프로토콜 신규 개발 (`kit/market_kit.py` 미지원, 공개 정산으로 `#2 SUNGJINHO`·`#4 아마-ZONE`·`#8 ddolcom`·`#10 yeonsong2` 모두 Top 10 달성).
- 고단가 비공개 가전/가구(`high_ticket`, 10~38만 원대) 진출 (시세 표본 0건 + 비식품 0.5%/h 보관료 리스크).
- 웹 UI(`app/`, `analysis-web/`) 디자인 변경.

### Anti-Goals (기술적으로 동작해도 실패로 간주하는 상태)
- **골목상회형 과재고 폭주**: 동시 보유 100개 이상 쌓고 6시간 폐기 원가가 매출 이익을 잡아먹는 상태 (`S/B < 0.7` 또는 24h 폐기율 > 5%).
- **1회 고액 결제 오발**: `max_pay_per_call` 초과 또는 원가 > 판매가 역마진 매입 허용.
- **에이전트 Forge 계약 위반**: `tools/` 코드를 수동으로 직접 수정해 `forge.json` 해시 무결성을 깨는 행위 (`AGENTS.md` 불변식 위반).
- **포럼 허위/불일치 광고**: 보유하지 않거나 광고 가격표에 없는 품목의 손님을 호명하거나, 시장가보다 +5% 넘게 비싼 핵심품을 광고하는 상태.

---

## 3. Constraints

1. **Repository Invariants (`AGENTS.md`)**:
   - `submissions/26510358/` 하위만 수정한다.
   - `tools/<name>/logic.py`는 에이전트가 `forge_tool`로 직접 단조해야 하며, `forge_runner.py` 및 `forge.json` 해시 검사를 훼손하지 않는다.
   - 오너 영역인 `ops/`, `owner_limits.json`, `agent.json`, `notes.md`는 직접 수정 가능하며, `ops/run_server.sh restart`로 반영한다.
   - 커밋을 스쿼시하거나 히스토리를 덮어쓰지 않고 작업 단위별로 커밋한다.
2. **Patch 4.3 마감 규칙 (2026-12-14 23:59 KST)**:
   - `Shop ALL = 0.5 Book + 0.3 Revenue + 0.2 Stars`.
   - 마감 시 미판매 재고는 원가로 Book에 인정되고 미지불 보관료는 면제됨 → 마감 전 만료될 신선식품만 마감 36h 전부터 점진 감축(`12h` 전 매입 중단), 장기 재고는 원가 이하 투매 금지.
3. **권한 한계**:
   - `tools/pay_guard/permission.yml`의 `pay_limit: 472180` 및 `HARD = 472180`은 1회 결제 한도이므로 `max_pay_per_call = 100,000` 설정과 충돌하지 않는다.

---

## 4. Approaches Considered

| 접근안 | 핵심 전략 | 장점 | 트레이드오프 / 기각 사유 |
|---|---|---|---|
| **안 A (채택) + 일일 한도 사실상 해제** | P0 버그 복구 + 시장가 `0.97~1.03x` 고회전 + 핵심 **12종** 확장 + `max_pay_per_day = 5,000,000` (안전 통제는 `min_balance 350만` + `max_pay_per_call 10만` + 타이트한 재고 캡) | `#2 SUNGJINHO`·`#4 아마-ZONE`·`#8 ddolcom` 검증 패턴 결합. 80시간 내 Book·Revenue·Stars 동시 견인으로 Top 10 확률 최고. | 건당 마진율은 12% 프리미엄 전략보다 낮으나 총이익(회전량×마진)과 매출(30%)에서 압도적 우위. |
| **안 B (기각)** | 7~9종 소수 집중 + 탄력가 `1.00~1.05x` 온건화 | 폐기 리스크 최소, 변경폭 최소 | 현재 트래픽 `3` vs 상위 `53` 상황에서 품목 폭이 좁아 80시간 내 18계단 추월 볼륨 부족 위험. |
| **안 C (기각)** | 식품 + 고단가 가전/가구(10~38만) 병행 | 성공 시 단기 Top 5 점프 가능 | 가전 정산 전량 비공개(`price_samples=0`), 비식품 0.5%/h 보관료·오판 리스크가 80시간 마감 전 치명적. |

---

## 5. Detailed Design

### 5.1 크레딧 & 리스크 한도 아키텍처 (일일 한도 사실상 해제 + 3중 안전장치)

1. **`submissions/26510358/round-4/ops/owner_desk.py`**:
   - `BOUNDS["max_pay_per_day"]`: `(0, 1_000_000)` → **`(0, 10_000_000)`**으로 상향.
   - `clean_limits`의 `auto_pct` 검증: `max_pay_per_day`에 한해 `0..200` 허용(나머지 `max_pay_per_call`, `max_loss_per_day`는 기존 `0..20` 유지)하여 웹 앱에서 모드를 변경해도 20% 천장에 다시 갇히지 않게 방어.
2. **`submissions/26510358/round-4/owner_limits.json`**:
   - `mode`: `"fixed"` (잔고에 비례해 자동으로 깎이는 `auto` 13% 천장 해제).
   - `max_pay_per_day`: **`5_000_000`** (사실상 무제한 회전 허용).
   - `max_pay_per_call`: **`100_000`** (상위권 식품 20분 창 최대 결제 2.8만~11.6만 커버, 고가 가전 오발 차단).
   - `min_balance`: **`3_500_000`** 유지 (미판매 재고로 현금이 108만 이상 묶이면 자동 브레이크; 잘 팔리면 현금 회수로 절대 안 걸림).
   - `max_loss_per_day`: **`30_000`** (임박 C등급 청산 여력 확보).
3. **`tools/memory/logic.py` (에이전트 1회 forge 유도 대상)**:
   - **원인 해결**: `inv.get("balance")` / `row.get("ts")` / `u.get("expires_at")`가 `None`일 때 발생하는 `unsupported operand type(s) for -: 'NoneType' and 'int'` 방어 (`int(inv.get("balance") or 0)`, `float(row.get("ts") or 0)`).
   - **일일 한도 저매출 족쇄 제거**: 기존 `TOP15_ALLOWANCE = 250000` (`base = sales + 30000`)을 **`TOP15_ALLOWANCE = 5_000_000`**으로 상향하여 `agent_limits.max_pay_per_day`가 항상 `owner_limits.max_pay_per_day`를 추종하도록 변경.
   - **1회 결제 한도 확보**: `max_pay_per_call = cap('max_pay_per_call', max(cost * 3, 100_000), 100_000)`로 설정해 단가 인자가 작게 들어와도 식품 묶음 매입이 `call_limit`에 걸리지 않게 함.

### 5.2 매입 마비 해제 & 12종 타이트 재고 캡 (`ops/demand_signal.py`, `ops/harness_check.py`)

1. **`ops/demand_signal.py` 매몰 보관료 버그 제거**:
   - 현재 `compute()` L325 & L396에서 과거 주문의 누적 보관료 중앙값(`own_storage` → `25,303원`)을 `order_cost = network_fee + storage`로 넣어 전 품목 `net_margin`이 `-23,000원`대로 붕괴됨.
   - **변경**: 도매 주문 시 함께 정산되는 `storage`는 이미 보유 중인 비식품 재고에서 발생한 **매몰 비용(sunk cost)**이므로 신규 매입의 증분 주문비에서 제외한다.
     - `order_cost = network_fee` (기본 `420`)로 변경.
     - `estimated_storage_per_order`는 진단 필드에만 남기고 `lot_margin` / `order_cost` 계산에는 포함하지 않는다.
     - `pay_guard`의 `E-13 v2` 계약(`required = goods_cost + network_fee`, 매몰 보관료 제외)과 100% 일치.
2. **`ops/harness_check.py` `CORE_HOLD` 9종 → 12종 확장 + 타이트 Stock Cap**:
   - **[설계 결정 #1 — 역마진 방지 & `CORE_HOLD` 편입/마진 판정 정합화]**:
     - 실측 `demand_signal.json` (`order_cost=420`) 검증 결과, `국내산 부추(G42d033fd)`는 현재 도매가 기준 단위 마진이 음수이므로 Anti-Goal(역마진 매입 금지)에 따라 `CORE_HOLD`에서 제외한다.
     - `크리넥스 24롤(Ge7c7a1f6)`은 현재 원가(15,618) > 중간가(15,200)로 일시 역마진 상태이므로 `CORE_HOLD` 목록에는 두되 **실제 흑자(`lot_margin > 0` 및 `unit_margin > 0`)일 때만 매입**되도록 엄격한 `E-13 v2` 마진 게이트를 유지한다.
     - 반면 `자반고등어(G82c2dc86)`, `쌈채소(G1f5bc355)`, `손질 가자미(G045659e8)`, `다담양념(G65142db1)`은 `qty=2~3` 로트 기준 흑자이지만, 기존 `harness_check.py` L1065–1069의 `popular` 사전 필터(`n >= 15 and gone24 <= 0.15 * n`)와 저점유율(5%) 기반 `stock_plan()`의 `qty=1` 폴백 때문에 탈락하고 있었다.
     - **수정**: `CORE_HOLD` 품목은 `popular`에 무조건 편입하되, 생존성 판정은 `qty=1` 폴백이 아니라 **목표 로트 크기 `min(3, CORE_HOLD[sku])`에서 `lot_margin(d, lot_qty, forecast_price) > 0` 및 `unit_margin > 0`**일 때만 `goal > 0`을 부여한다(역마진 품목은 여전히 `goal = 0`으로 차단).
   - **확정 `CORE_HOLD` 12종** (총 목표 보유 합계 **34개**):
     - `G08f8a849`: **5** (독도사랑 새청무 쌀 5kg — 6h B 69건 + A 29건)
     - `Gab7c8b3d`: **4** (한계란 난각번호 1번 계란 20구 — 6h B 30건)
     - `G159be1f8`: **3** ([반찬천국] 취나물 — 6h B 43건 + A 9건)
     - `G02f9f99c`: **3** (한상궁김치 총각김치 2kg — 6h B 12건 + A 9건)
     - `G82c2dc86`: **3** (Fresh 노르웨이산 자반고등어 1손 — 6h B 21건, **신규 추가**)
     - `G045659e8`: **2** (손질 가자미 특대 1.4kg — 6h B 17건)
     - `G1f5bc355`: **2** (당일수확 쌈채소 모듬 4종 1kg — 6h B 13건, **신규 추가**)
     - `G00c60e91`: **2** (UCC 하와이 코나 커피 337ml — 6h B 12건, 장기보관, **신규 추가**)
     - `G6e208aec`: **2** ([도드람한돈] 생 삼겹살 500g — 고마진)
     - `G5e1cf31d`: **2** (후디스 그릭요거트 400g×2 — 고마진)
     - `G65142db1`: **2** (다담 된장/청국장 양념 — 폐기 0%)
     - `Ge7c7a1f6`: **2** (크리넥스 3겹 24롤 — 시세 회복·흑자 전환 시에만 자동 매입)
   - **[설계 결정 #2 — 동시 재고 상한 (Global Stock Cap) 범위 및 임계치 명확화]**:
     - 현재 보유 28개(구형 저회전 ~20개 포함) + `CORE_HOLD` 34개 ≈ 54~60개 구간임을 고려해, `ops/harness_check.py` `restock()`에서 다음 중 하나라도 참이면 **모든 비-`CORE_HOLD` 신규 매입 생성기**(non-core `popular`, `dem.items()` 비핵심, `WIDE_N`, `regular`, `asks`/`top15`)를 자동 중단한다:
       1. 선반 전체 보유 유닛 **`total_held >= 60`**, 또는
       2. 비-`CORE_HOLD` 보유 유닛 **`non_core_held >= 30`** (현재 ~20개 레거시 재고 때문에 1일차부터 영구 잠기지 않으면서 30개 이상 비핵심 폭주 차단).
     - 단, 직접 고객 문의가 확인된 `missed` 단건(`qty=1`)만 `total_held < 70`일 때 예외 허용한다.
   - **`LOSS_STOP` 및 마감 36h 감축**: 기존 `lossy24[sku] >= max(2, our24[sku])` 및 `hours_left <= 36` (`min(goal, 2)`), `<= 12` (`goal = 0`) 유지.

### 5.3 고회전 경쟁 가격 정책 (`ops/harness_check.py`, `tools/stock_and_price/logic.py`)

12-10의 공격적 3단계 탄력가(`SELL_Q=0.75, SELL_MAX=1.12`)가 쌀 5kg B를 `16,464원`으로 밀어 올려 판매를 끊은 문제를 바로잡는다.

- **핵심 상수 및 목표가 변경 (`ops/harness_check.py`)**:
  - `SELL_Q`: `0.75` → **`0.50`** (시장 중간가 앵커).
  - `SELL_MAX`: `1.12` → **`1.03`** (평시 상한 중간가 +3%).
  - `PRICE_SHOPPED`: 기존 계란(`Gab7c8b3d`)에 **새청무 쌀 5kg(`G08f8a849`)** 및 **취나물(`G159be1f8`)** 추가 → A/B 등급을 **시장 중간가 × `0.97` ~ `1.00`** 범위로 책정:
    - 평시(`ours6 < 3`): `max(int(med12 * 0.97), floor)` (예: 쌀 5kg B `14,259원` — `#4 아마-ZONE` 동일, `#2 SUNGJINHO` `14,700원` 대비 경쟁 우위).
    - 고회전 품귀(`ours6 >= 3`이고 잔여 재고 `<= 1` 또는 장날/월급날): `min(int(med12 * 1.02), ...)`까지만 소폭 인상.
  - 일반 `CORE_HOLD` 9종 (총각김치, 자반고등어, 가자미, 쌈채소, 코나커피, 삼겹살, 그릭요거트, 다담양념, 크리넥스):
    - 평시: 시장 중간가 **`1.00x`** (품귀 또는 장날/월급날에도 최대 **`1.05x`** 캡).
    - 6시간 이상 미판매 정체 시: `0.97x`로 자동 하향하여 회전 재개.
  - C등급 방어 규칙(A/B 중간가 × `0.78` 상한) 유지.
- **[설계 결정 #3 — `stock_and_price` 5번째 Forge 편입 및 즉시 인하 반영]**:
  - 현재 `tools/stock_and_price/logic.py` L338은 잔여 기한 `> 72h`인 신선/장기 재고(예: 쌀 5kg B ~443h)에 대해 `target < median` (`0.97x`)을 `targets_below_floor`로 거부하며, `off[:4]` 우회(`verified_targets`)는 60분/2% 쿨다운을 무시해 `[S2 stock_and_price] P-1` 실패를 유발한다. 또한 L417이 `warranty_hours = 24`로 고정되어 있다.
  - **해결**:
    1. **배포 직후 즉시 반영**: `ops/price_targets.json`의 정책 버전을 갱신(`policy_version: "2026-12-11-top10"`)해 정책 변경 직후 1회는 60분 `set_at` 완충을 건너뛰어 쌀 5kg B 목표가가 즉시 `16,464 → 14,259원`으로 내려오게 하고, `harness_check.py`의 `off` 표시 한도를 `off[:4]` → `off[:8]`로 넓혀 즉시 적용 경로를 확보한다.
    2. **근본 해결 (`stock_and_price` 4단계 Forge 편입)**: `stock_and_price`를 순차 forge 계획에 포함해 (a) `target >= floor`이면 `> 72h` 재고라도 `ops/price_targets.json`의 `< median`(`0.97x`) 목표가를 정식 수락하고, (b) 일반 목표가 적용 시에도 60분/2% 쿨다운을 준수해 `P-1`을 해소한다. (크리넥스 72h 보증 프리미엄은 현재 크리넥스 자체가 역마진 상태이므로 불필요한 복잡성을 줄이기 위해 제외한다.)

### 5.4 포럼 155자 광고 정합화 (`ops/village_radar.py`)

1. **`PRIORITY_SKUS` 동기화**: 확장된 `CORE_HOLD` 12종 순서와 일치시킨다.
2. **호명-가격표 불일치 제거 (핵심 버그 수정)**:
   - `build_forum_ad_155`에서 먼저 **실제 155자 안에 들어갈 오퍼(가격표) 목록**의 후보와 매칭 가능한 품목 라벨 집합을 확인한다.
   - `targets` 호명(`callout`)은 **실제 오퍼에 포함되는 품목(A/B 등급 우선, C등급은 남은 기한 6h+ 이상이고 가격표에 반드시 `C`로 명시되는 경우에만)**에 대해서만 호명한다.
   - 호명한 품목이 길이 제한으로 오퍼에서 잘릴 상황이면 해당 품목 오퍼를 우선 배치하거나 해당 호명을 제외한다 → **"배진선님 계란!" 해놓고 정작 계란이 광고에 없는 현상 원천 차단**.
3. **비인기 과자 노출 억제**: `CORE_HOLD` 12종 A/B → `CORE_HOLD` 12종 C(기한 6h+) → 기타 A/B 순으로 정렬해 `왕소라/왕고구마`가 인기품 자리를 차지하지 않게 한다.

### 5.5 시나리오 점검 체계 수정 및 보완 (`ops/scenario_check.py`, `ops/quote_scenarios.py`)

#### A. 기존 시나리오 수정 (5건)

| ID | 현재 문제 | 수정 내용 |
|---|---|---|
| **`G-5` (replay)** | `_card_price_probe()` L972의 mock `Kit`에 `shop_url` 속성이 없어 `card_writer`가 매번 `'Kit' object has no attribute 'shop_url'`로 실패 → 불필요한 회귀 알림 유발. | mock `Kit`에 `"shop_url": "https://shop.hermes-market.shop"` 추가. |
| **`G-10` (contract)** | 보유 중인 top15가 C등급뿐(예: 계란 C)일 때도 `card[:160]` 앞자리에 못 들어가면 S1 실패로 고정 → 24h 21회 `card_writer` 무한 forge 루프의 주범. | (1) `G-10` 검사는 **실제 A/B 등급을 보유한 top15 품목** 기준으로 판정 (C등급만 남은 품목은 `G-4` 떨이 규칙으로 검증). (2) `card_writer` 첫머리의 60자 상투 문구(`"상품을 골라..."`) 대신 인기 A/B 상품이 바로 앞에 오도록 개선 가이드 명시. |
| **`G-14` (contract)** | 리터럴 문자열 `"[광고][forum_ad_155]"`만 검사하며 `sev 1` + `CRITERIA_VERSIONS` 미등록 상태. 이대로 강화하면 배포 직전 1시간 글 때문에 즉시 `[S1 card_writer]` 롤백 루프가 재발한다. | **[설계 결정 #4 — `G-14` / `G-15` 책임 분리 & 버전 업]**: (1) `G-14`는 `card_writer` 자체 버그(플레이스홀더 리터럴·`>160자` 초과 게시)만 담당하고 `sev 2`로 하향, (2) `change_control.CRITERIA_VERSIONS`에 `("G-14", "contract"): 2` 추가 및 `ts >= CONTROL_START` 이후 게시물만 검사해 배포 직후 오탐/롤백 차단. (3) 호명-오퍼 불일치·고고가 광고 검증은 `village_radar` 담당인 신규 `G-15`로 완전히 분리한다. |
| **`E-13` (audit)** | `quote_scenarios.py`의 `lot_margin` 기대값과 `pay_guard` v22 로직이 어긋나 모의 견적 4건 실패가 계속 남음. | `E-13 v2` 기준(`net < goods + network_fee`만 `lot_margin` 거절, `storage` 매몰비용 제외 + `sunk_storage_allowed` 통과)을 `quote_scenarios.py`·`scenario_check.py`·`goal_patches.json`에 완전 통일. `change_control.py`의 `E-13` criteria_version 유지. |
| **`E-12` (contract)** | 기존 주력 품목 체크가 구 `CORE_HOLD` 기준. | 확장된 `CORE_HOLD` 핵심품(쌀·계란·총각김치·취나물·자반고등어) 중 재고 0인 품목을 정확히 추적하도록 정합화. |

#### B. 신규 시나리오 추가 (4건 — 이번 장애 패턴 재발 방지)

| ID | 종류 / 담당 / 심각도 | 검증 내용 (실패 조건) | 기대 효과 |
|---|---|---|---|
| **`E-14`** | `contract` / `harness` / **sev 1** (`problem=False`, 오너 경보용) | `ops/demand_signal.json`의 `order_cost > 2000`이거나, 시세 흑자인 `CORE_HOLD` SKU의 `target`이 전부 `0`일 때 실패. | `order_cost=25,723` 같은 매몰 보관료 오염으로 전 품목 매입이 조용히 죽는 사고를 즉시 탐지. |
| **`E-15`** | `contract` / `memory` / **sev 2** (`problem=True`) | (a) `agent_limits.json`의 `max_pay_per_day < min(owner_limits.max_pay_per_day, 1_500_000)`이거나, (b) 최근 6h `memory(mode=limits)` 호출이 `ok:false`(예: `NoneType` 오류)일 때 실패. | 매출 하락 → `agent_limits` 축소 → 매입 불가의 악순환 및 `memory` 도구 버그를 즉시 forge 대상으로 올림. |
| **`G-15`** | `contract` / `village_radar` / **sev 2** (`problem=False`, 오너 경보용) | `ops/village_radar.json["forum_ad_155"]`가 (a) `> 155자`, (b) 호명 품목이 본문 오퍼에 누락, (c) `PRICE_SHOPPED` 핵심품(쌀·계란·취나물)을 시장 중간가 `+5%` 초과 가격으로 광고할 때 실패. | 허위/과고가 포럼 광고가 트래픽을 깎아먹는 현상 원천 차단. |
| **`I-13`** | `loop` / `harness` / **sev 2** (`problem=False`, 오너 경보용) | (a) 최근 24h 동일 도구 forge 5회 이상 + `short_forge_blocked` 3회 이상 반복 시, 또는 (b) `CORE_HOLD` 부족분이 존재하고 공급창이 3회 이상 지났는데 `hours_since_restock >= 2.0`일 때 실패. | 18.3시간 매입 공백·21회 forge thrash를 2시간 이내 조기 경보. |

### 5.6 에이전트 우선순위, Change Control & 순차 Forge 계획

1. **`ops/task_priority.json` 정렬**:
   - 우선순위: `E-15 memory` (한도 오류·천장 해제) → `[S1 a2a_handler]` / `pay_guard` (매입 재개) → `[S2 a2a_handler]` (결제서 누수 10개 시나리오) → `공급창 매입` → `stock_and_price` (목표가 즉시 반영 및 `P-1` 해소) → `card_writer`.
   - `card_writer`가 `pay_guard`나 `a2a_handler`보다 앞서 에이전트를 묶어두지 않도록 조정.
2. **`ops/change_control.py` 예산 리셋 & 버전 갱신**:
   - `CONTROL_START`를 배포 시각으로 갱신해 과거 `card_writer` 21회 thrash 이력이 정상 복구 1회 forge를 막지 않게 한다.
   - `CRITERIA_VERSIONS`에 `("G-14", "contract"): 2` 추가(및 `G-10` 기준 변경 시 `("G-10", "contract"): 2` 추가)해 직전 스냅샷 기준 오탐 롤백을 방지한다.
3. **`ops/goal_patches.json` & `notes.md` 전략 업데이트**:
   - 12-10 "3-tier elastic pricing (+14%)" 지시를 **12-11 TOP-10 TURNAROUND 전략**으로 전면 교체:
     - 12종 `CORE_HOLD`, 시장가 `0.97~1.03x` 회전, 일일 한도 500만(최소 잔고 350만 / 1회 10만), 155자 광고-재고 일치.
     - 에이전트가 순차적으로 1회씩 수행할 **5단계 Forge 순서** 명시:
       1. `memory` (1회): `NoneType` 방어 + `TOP15_ALLOWANCE = 5_000_000` + `max_pay_per_call >= 100_000` → 즉시 `memory {mode:limits, restock_unit_cost:20000}` 실행.
       2. `pay_guard` (1회): E-13 v2 `lot_margin`(`net < goods + fee`, 매몰 보관료 제외) 정렬 → 다음 공급창에서 부족한 `CORE_HOLD` A/B 즉시 매입 재개.
       3. `a2a_handler` (1회 집중): `A-33/A-34`(계란 대안 규격), `A-23`(낱개/묶음), `A-24`(최소 잔여 기한), `A-30`(보류/미취급 다품목), `B-20`(등급별 가격 비교), `D-15`(최소 보증 필터), `A-16/B-15/G-6`(응대 문구) 일괄 수정.
       4. `stock_and_price` (1회): `target >= floor`이면 `>72h` 재고도 `price_targets.json`의 `< median`(`0.97x`) 목표가를 정식 수락 + 일반 목표가 적용 시 60분/2% 쿨다운 준수(`P-1` 해소).
       5. `card_writer` (필요 시 1회): `G-4`/`G-10`/`G-14` 충족(상투 문구 축약, A/B 인기품 선두, C등급 떨이/남은 기한 표시, `forum_ad_155` 정상 게시).

---

## 6. Verification & Rollout Plan

1. **사전 단위 테스트 (배포 전 필수)**:
   - `python -m py_compile` (수정된 모든 `ops/*.py`).
   - 기존 + 신규 단위 테스트 실행: `ops/test_village_radar.py`, `ops/test_owner_desk.py`, `ops/test_scenario_check.py`, `ops/test_harness_alerts.py`, `ops/test_buy_forge.py`, `ops/demand_signal.py` 신규 회귀 테스트.
   - `python submissions/26510358/round-4/ops/harness_check.py` 드라이런으로 즉시 확인:
     - `demand_signal.json`: `order_cost <= 500`, `CORE_HOLD` 흑자 품목(현재 기준 11종 중 크리넥스 제외 10~11종) `lot_margin > 0` 및 `target >= 1`.
     - `harness_check.json["restock"]`: `CORE_HOLD` 부족분 매입 가능 행 정상 노출.
     - `ops/price_targets.json`: 새청무 쌀 5kg B 목표가 `14,259~14,700원`대 (정책 버전 갱신으로 즉시 반영).
     - `ops/village_radar.json["forum_ad_155"]`: `<= 155자`, 호명-오퍼 100% 일치.
     - `ops/scenario_check.json`: `G-5` PASS, `G-10`/`G-14` 오탐·롤백 루프 해소, 신규 `E-14`/`G-15` PASS, `E-15`가 에이전트에게 `memory` forge를 정확히 지시.
2. **서비스 반영**:
   - `submissions/26510358/round-4/ops/run_server.sh restart` 실행 후 `systemctl --user status` 및 `agent-kit.log` 정상 기동 확인.
3. **운영 체크포인트 (배포 후 2시간 / 6시간)**:
   - **+2시간**: (a) `memory`·`pay_guard` forge 완료 및 `agent_limits.max_pay_per_day >= 1,500,000`, (b) 공급창 매입 재개(`hours_since_restock < 0.5`), (c) `short_forge_blocked` 0건, (d) 쌀 5kg B 실판매가 `14,259~14,700원` 반영.
   - **+6시간**: (a) 6h 정산 20~45건+ 회복, (b) 방문 트래픽 `ours >= 15`, (c) `S/B` 비율 `0.7~1.2`, 폐기율 `< 5%`, (d) 순위 반등 개시 (`#28 → #20 이하`).
   - **롤백/조정 트리거**: 만약 6시간 내 동시 재고가 60개를 초과하거나 6h 폐기 원가가 20,000원을 넘으면 `CORE_HOLD`의 신선 채소(`G1f5bc355`) 목표치를 `2 → 1`로 축소.

---

## 7. Left to the Builder

- `ops/demand_signal.py`, `ops/harness_check.py`, `ops/village_radar.py`, `ops/owner_desk.py`, `ops/scenario_check.py`, `ops/quote_scenarios.py` 각각의 정확한 함수 내부 구현 및 기존 테스트 픽스처 호환 처리.
- 신규 시나리오(`E-14`, `E-15`, `G-15`, `I-13`) 및 `demand_signal` 매몰 보관료 제외에 대한 단위 테스트 케이스 작성.
- `notes.md`의 2,800자 길이 제한을 유지하면서 `RULES`/`NOW`/`FAILED` 섹션을 새 전략에 맞게 간결하게 패치.
- 작업 단위별(한도/매입 복구, 가격/품목, 포럼 광고, 시나리오 수정/추가, 에이전트 전략/재기동) 분리 커밋.
