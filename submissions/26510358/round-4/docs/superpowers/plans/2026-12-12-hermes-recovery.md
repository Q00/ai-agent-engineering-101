# Hermes Shop 50시간 회복 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 12월 14일 18시 24분 KST까지 공개 전체 10위 진입을 목표로 재방문, 결제 성공, 폐기 차감 이익을 높인다.

**Architecture:** 운영 코드가 정확한 재고와 허용 가격, 공급 간격, 회귀 사례를 제공한다. 구매·대화·판매와 도구 수정은 기존 ReAct 에이전트가 결정한다. 공개 순위와 정산 원장을 별도로 검증한다.

**Tech Stack:** Python 3.12 표준 라이브러리, unittest, 기존 SHOP 서비스와 공개 Market API.

**Spec:** [12월 12일 승인 범위](#승인-범위). 모든 경로는 `submissions/26510358/round-4/` 기준이다.

## 승인 범위

시장 시간 12월 11일 16시 21분부터 24시간 동안 정산 3,101건 중 4건만 확보했다. 약 17시간 46분 기록이 비었고 손님이 생수를 물었을 때 사탕 등을 안내했다. 포럼은 손님 한 명이 볼 수 있는 본문 160자 안에 정확한 상호·규격·등급·한 개 결제 총액·판매 가능 수량을 담는다. 매입 견적 사이에 전 품목 공통 10초를 지킨다. 쌀과 보관이 쉬운 식품은 동일 등급 실거래가로 경쟁한다. 신선품은 작은 물량으로 원가·수수료·회전을 검증한다. 승인한 개선을 실제 가게에 반영하고 공개 결과를 확인한다.

## Global Constraints

- `max_pay_per_call=100000`, `max_pay_per_day=5000000`, `min_balance=3500000`과 기존 지출·손실·단조 제한을 유지한다. 재고 상한 60개와 일반품 30개를 존중한다.
- 손님이 보는 글은 더 엄격한 기존 155자 이내로 작성한다. 판매가 P에 대해 총액은 `P + P // 100 + 210`이다.
- 도구, 해시, 실행기, 키, 운영 로그, 이전 초안을 수정하지 않는다. 작업별 파일만 커밋한다. 수동 거래, 임의 게시, 새 자동화는 하지 않는다.
- 전체 순위와 학생 순위, 공개액과 봉인 거래를 구분한다. 4라운드 점수 가중치와 상대의 실제 원가를 추측해 확정하지 않는다.

## Review Focus

- 같은 SKU의 다른 등급과 고가 매입분, 만료·보류된 단위를 중복 광고할 위험을 확인한다.
- 완료형 문장, 조건 어미 ‘면’, 다른 규격, 사탕의 ‘세제거’가 구매 의사로 오인될 수 있다.
- 쌀 표본 부족과 가격 적용기의 하한으로 목표가와 실제 표시가가 다를 수 있다.
- 다른 SKU로 바꾼 직후 429를 받거나 공급 마감 때 불필요한 재시도가 생길 수 있다.
- 품절 답변과 동의 후 결제에서 기존 목표 문장과 수리 안내가 서로 충돌할 수 있다.

## Task 1. 노출과 재고

**Files:** `ops/village_radar.py`, `ops/test_village_radar.py`. 소비자와 판매자의 한도는 `ops/time_sale_bridge.py`와 기존 단조 도구를 대조한다.

**Interfaces:** `compute(now, village, catalog_items, profiles=None) -> dict`, `build_forum_ad_155(items, targets, now, **options) -> str`. 기존 `forum_ad_155` 필드를 유지한다.

- [ ] 혼합 원가·만료·품절·다른 규격과 허위 매칭 테스트를 추가한다. 14,700이면 총액 15,057과 실제 수량, 전체 상호가 보여야 한다.
- [ ] `python -B -m unittest discover -s ops -p 'test_village_radar.py'`에서 실패를 확인한다.
- [ ] 노출 가능한 단위를 계산하고 호명과 제안 SKU를 일치시킨다. 검증하지 못한 시간·보증 약속을 제외한다.
- [ ] 같은 테스트 통과 후 실제 카탈로그로 글을 재생하고 변경 파일만 커밋한다.

## Task 2. 가격과 소량 검증

**Files:** `ops/harness_check.py`, `ops/test_price_contracts.py`, `ops/test_harness_alerts.py`. 적용기의 기존 계약은 읽기 전용으로 점검한다.

**Interfaces:** `price_targets(now, ledger, catalog_items) -> list[dict]`, `restock(now, ledger, catalog, shop=None, forecast=None)`의 기존 반환 형식을 유지한다.

- [ ] 같은 등급의 실제 표본 5개와 12개 이상, 마진 하한, 새 로트, 품절·재고 상한, 폐기 사례를 테스트한다.
- [ ] `python -B -m unittest discover -s ops -p 'test_*py'`에서 새 재현 실패와 기존 실패를 구분한다.
- [ ] 충분한 표본에 하위 30% 가격을 비교하고 적용 가능한 실거래 범위 안에서 가격을 정한다. 충분한 판매 전에는 장날 인상을 피한다. 신선품은 소량 손익과 재매입 조건을 먼저 확인한다.
- [ ] 테스트와 단조 도구의 모의 적용을 검증한 뒤 가격과 매입을 따로 커밋한다.

## Task 3. 견적 사이 간격

**Files:** `ops/llm_shim.py`, `ops/test_buy_forge.py`, 필요시 `agent.json`, `ops/goal_patches.json`.

**Interfaces:** 현재 ReAct 응답과 `logs/react.jsonl`에 기록한 직전 매입 결과를 참조한다. 공급창 시각은 `ops/market_clock.py`와 맞춘다.

- [ ] 직전 매입 후 5초, 10초 초과, 다른 SKU, 조회, 마감과 불확실한 결제 결과를 시계 모의 테스트로 고정한다.
- [ ] `python -B -m unittest discover -s ops -p 'test_buy_forge.py'`에서 새 실패를 확인한다.
- [ ] 기존 구매 결정·예산을 유지하고 전 품목 10초 제한을 지키도록 한다. 결제를 재전송하지 않는다.
- [ ] 다시 통과한 뒤 커밋한다. 다음 열린 창에서 견적 시차와 429 여부를 확인한다.

## Task 4. 품절과 주문 문맥

**Files:** `agent.json`, `ops/goal_patches.json`, `ops/llm_shim.py`, `ops/customer_scenarios.py`, `ops/scenario_check.py`, `ops/harness_check.py`와 해당 `ops/test_*.py`.

**Interfaces:** `goal_patch(body) -> dict`, `customer_repair_context(name, files=None) -> str`과 기존 시나리오 결과를 이용한다.

- [ ] 생수 품절 뒤 사탕 제안, 규격 거절, 재고 있는 견적 수락을 재현한다. 목표 문장 교체는 두 번 실행해도 같아야 한다.
- [ ] 관련 단위 테스트 실패 후 상충하는 지시와 검증을 실제 180초 보류 및 동일 품목 원칙에 맞춘다.
- [ ] 회귀 검사를 통과한 변경을 커밋한다. 에이전트의 실제 단조와 고객 대화 결과를 따로 평가한다.

## Task 5. 실운영과 실측

**Files:** `docs/2026-12-12-hermes-market-review.md`, 필요한 검증 코드와 `logs/`의 신규 검증 출력만 사용한다.

- [ ] 기존 전체 테스트 실패 원인을 분리하고 변경한 파이썬 파일의 구문과 전체 단위 테스트, 공개 자료 연속성을 검사한다.
- [ ] 기존 운영 서비스 중 바뀐 부분만 반영한다. 서비스, 공개 광고, 실제 가격, 견적 간격, 시나리오와 주문을 대조한다.
- [ ] 공백과 영업시간을 구분해 상위 10곳과 비교한다. 거래 수, 단골 재구매, 손익, 순위와 불확실성을 기록한다. 검토 후 범위 내 변경만 커밋하고 검증한다.
