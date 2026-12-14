# Hermes Shop Wave 3 Profit & Traffic Accelerator Design (2026-12-11)

## 1. Intent & Why

24시간·48시간 Monte Carlo 시뮬레이션 결과, 기준 속도(일 135건)만으로는 마감 `#12~#13`에서 Top 10 문턱에 걸릴 확률이 높으며, 마감(`2026-12-14 23:59 KST`)까지 Top 10에 안착하려면 **일 180~200건+ · `Book` 일 +30만 이상**으로 끌어올려야 한다. 최근 15시간 시장 장부와 손님 포럼 실측에서 확인한 5대 미개척 레버(1~3 + 4A + 5A)를 반영한다.

## 2. Goals, Non-Goals, Anti-Goals

### Goals
1. **포럼 `replies=0` 빈집 스나이핑**: `forum_leads()`가 `GET /api/forum?role=buyer&limit=80`을 직접 조회하고, LLM 캐시 누락 글까지 결정론적 규칙(`village_radar.INTENT_RULES` + `pack_demand.word_matches`)으로 매칭해 **우리 A/B 실재고로 해결 가능한 `replies=0` 손님 스레드**를 우선 포착한다. 단, 5분 포럼 슬롯을 `card_writer` 메인 155자 광고와 공유하므로 연속 답글 상한(2건)을 두어 메인 광고를 굶기지 않는다.
2. **핵심 수익 3대장 2단계 마진 & 보유 밀도 상향**:
   - `CORE_HOLD` 목표 수량 상향: `새청무 쌀 5kg(5→7)`, `총각김치 2kg(3→5)`, `손질 가자미(2→4)`.
   - `새청무 쌀 5kg` 2단계 가격: 트래픽 점화 구간(`ours6 < 3 and ours24 < 10`)은 `0.97x` 정면 경쟁가(`~14,259`), 회전 입증 후(`(ours6 >= 3 or ours24 >= 10)` and 비정체)에는 **`1.04x` 중간가(`~15,288`, `SUNGJINHO 15,550`/`Daintlab 16,833`보다 여전히 저렴)**로 상향해 건당 순이익을 `+2,770 → +3,780원`(+36%) 확대.
3. **장기 흑자 3종 `CORE_HOLD` 확장 (12 → 15종, 총 46유닛 <= 60캡)**:
   - `G3c4127d8`(백미 쌀 2kg, target 3, GP +910원), `G00b8acf0`(몽베스트 생수 2L×6병, target 3, GP +629원), `G0746760c`(동서 둥굴레차 50T, target 3, 15h 77건, GP +333원 — 흑자 게이트 유지).
   - `village_radar.py`의 `PRIORITY_SKUS`·`INTENT_RULES`·`SHORT_LABELS` 동기화.
4. **4A 동적 보증시간 (`min(24, max(1, int(남은시간)))`)**:
   - `ops/price_targets.json` 각 행에 `warranty_hours` 권장값(기본 `24`, 소비기한 `< 24h` 식품만 `max(1, int(남은시간))`)을 부여.
   - `ops/scenario_check.py`에 `P-2` 감사 체크를 추가해 소비기한 `< 24h` 식품이 `warranty_hours: 24`를 유지할 때 `stock_and_price`가 1회 소폭 forge로 동적 보증을 적용하도록 유도(`a2a_handler` 수정 불필요).
5. **5A Patch 4.3 마감 36h 엔드게임 분리**:
   - `ops/harness_check.py`에서 마감 `<= 36h` 감축 / `<= 12h` 매입 중단을 **마감 전 만료되는 신선식품에만** 적용하고, 마감 이후까지 유지되는 **장기 흑자품(쌀 5kg/2kg·생수·둥굴레차·커피·크리넥스·양념·칼국수·과자·비식품)**은 마감 **4시간 전까지 정상 목표 유지(`2~4h` 구간 최대 2개, `<= 2h` 중단)**하도록 수정.

### Non-Goals / Anti-Goals
- 봉인결제(Sealed checkout) 신규 구현 (Top 10 중 6곳이 공개결제, 잔여 79h 리스크 과다).
- `tools/` 수동 편집 (`AGENTS.md` 불변식 준수 — `stock_and_price` 보증 로직은 에이전트가 `P-2`를 보고 직접 forge).
- `forum_reply`가 `card_writer` 155자 광고 슬롯을 100% 독점하거나, 재고 없는 스레드에 '없습니다' 답글을 다는 행위.

## 3. Approaches Considered

| 영역 | 채택안 | 대안 (기각 사유) |
|---|---|---|
| 1번 포럼 답글 | `role=buyer&limit=80` + 결정론적 폴백 매칭 + `replies=0` 우선 + 연속 2건 후 메인 광고 교대 | 전체 포럼 LLM 캐시만 의존(현행: 90% 누락) / 무제한 답글(메인 155자 광고 마비) |
| 4번 보증시간 | **4A (채택)**: 기본 24h + `<24h` 임박 식품만 `min(24, max(1, 남은시간))` | 4B 식품 일괄 1h(기존 24h 보증 규칙·광고 충돌) / 4C 보류(만료 임박 환불 노출) |
| 5번 마감 36h | **5A (채택)**: 마감 전 만료 신선품만 36h 감축·12h 중단, 장기 흑자품은 4h 전까지 정상 매입 | 5B 전 품목 12h 중단(Patch 4.3 원가 Book 인정·보관료 면제 혜택 포기) |

## 4. Verification Plan
- `ops/test_harness_alerts.py`: 15종 `CORE_HOLD`, 쌀 5kg 2단계 가격(`ours6<3` 0.97x → `ours6>=3` 1.04x), `forum_leads` `role=buyer` + `replies=0` 폴백 매칭 & 연속 답글 슬롯 보호, Patch 4.3 장기품 vs 신선품 마감 분기, `price_targets` `warranty_hours` 필드 검증.
- `ops/test_scenario_check.py`: `P-2` 동적 보증 감사 시나리오 검증.
- 전체 단위 테스트 + `py_compile` + `ops/village_radar.py` + `ops/harness_check.py` 실전 실행 확인 후 커밋·재기동.
