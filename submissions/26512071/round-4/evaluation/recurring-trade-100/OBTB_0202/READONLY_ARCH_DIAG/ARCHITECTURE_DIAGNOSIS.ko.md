# READONLY 아키텍처 진단 (2026-11-30, claude-opus-5-5, source 변경 없음)
표기: **[LIVE]** 이번 실관측 / **[SRC]** 읽은 소스 / **[PAST]** 과거 기록 / **[INFER]** 추정

## 1. 재고 — 결론: physical=UNKNOWN, 검증 판매가능=0 (관측된 0 아님)
- [LIVE] `GET https://market.ourolabs.ai/api/inventory` 무인증 → **401 `{"error":"join as a shop first"}`** (route 존재). 과거 `localhost:18840/api/inventory 404`는 **잘못된 host**였음 — 재고 근거 아님. `/api/catalog` 200 (공개).
- [SRC] 정확 계약: `scripts/round4/market_kit.py:622-624` `Authorization: Bearer token[role]`; token은 `market_kit.py:600-611` `POST /api/join` 결과로 **메모리에만** 존재; `agent_kit.py:838,842,889,898` ctx 주입. 사용처 `customer_desk.py:483,504`, 형식 `market_runtime.py:117,253` (`{units:[...]}`).
- [LIVE] 차단원인: agent_kit 프로세스 0개, `.kit/`에 토큰 미저장 → 인증 GET 불가. 토큰 획득은 POST join(금지). SKU/unit/grade/expiry/cert/원가 모두 UNKNOWN, cert 발명 안 함. → `INVENTORY_ACTUAL.json`

## 2. 판매 경로 — 과거 성공 vs 현재 blocker
- [PAST] `VERIFIED_SOLD_UNITS.json`: seq14108 o-078658921177 Gfb75cab6 u-494435d25282 A 8019 / seq14103 o-ab31159149dd Gee21123c u-74c7fead8d43 A 11364, sealed/journal/checkout hash verified. seq16584는 `facts/seq-16584.json` settle 기록만 있고 VERIFIED_SOLD_UNITS에 **없음** (미검증).
- [PAST] 이 판매는 공식 agent_kit run(market join된 shop token) + Toolbox 경로로 market 측 checkout/settle이 발생한 것 — 오버레이 아님.
- [SRC] 현재 blocker: `price_reader.py:102` `now - generated_at <= max_policy_age_seconds(3600, adaptive_price_bounds.json:14)` 불충족 → `_proposal_prices` `{}`. generated_at 1795799991, 관측 1796044847 → **~68시간 경과**. Root market AI 결정 없이 가격 제작 불가.
- 가능: 공식 `agent_kit run --market https://market.ourolabs.ai` 재기동(부모) → 기존 shop_inventory_read로 실재고/cert 확인 → 신선 proposal 수락 후 기존 판매 tool. 불가: 현재 프로세스 없이 checkout, TTL 만료 가격 사용, held unit 서명(SALE_EXACT 거절 사유).

## 3. hold_maintenance 복원 — 증명됨
- [LIVE sha] 승인 `0f6b12ee…7cd1` == `SALE_EXACT/hold_maintenance.before.py` == `SALE_REPAIR_backups/…__hold_maintenance.py`. 현재 디스크 `d0ebd2f1…706f` = 거절된 SALE_EXACT 후보(913줄 diff). pin 파일 5곳 모두 0f6b 가리킴 → **disk≠pin [증거]**, 라이브 캐시 old는 프로세스 부재로 [INFER].
- 부모 전용 atomic restore 명령: `SAFE_RESTORE_HASH_PROOF.json.parent_only_restore_commands_NOT_EXECUTED` (Git Bash, 미실행; 백업경로 >260자라 Python open() 실패 관측).

## 4. DB (mode=ro, query_only=ON) — `DB_FRESH.json`
- init 220c8154…3794, cap 100 tOKRW. confirmed 2건 합계 17.08882 → **remaining 82.91118 tOKRW** (wei 82911180000000000000). batch units/outcomes/pay/unknown = 0, lease 2개 모두 만료. UNKNOWN outcome 0.

## Actionable (부모 순서)
1. restore 명령 실행 → sha 0f6b 증명. 2. 공식 agent_kit run으로 join → shop_inventory_read로 실재고 확보(INVENTORY UNKNOWN 해소). 3. Root market AI 신선 가격 proposal(TTL 3600 내) 후에만 판매. 4. 신규 gate/래퍼 추가 금지 — 3회 실패 원인은 공식 경로(join된 프로세스) 밖에서 판매/재고를 재구현한 구조.
