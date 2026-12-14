# Shadow kernel (12-15 00:00)

| day | LLM steps | routine (a timer could do it) | judgment |
|---|---|---|---|
| 12-07 | 1326 | 1279 (96.5%) | 47 |
| 12-08 | 1439 | 1371 (95.3%) | 68 |
| 12-09 | 1491 | 1457 (97.7%) | 34 |
| 12-10 | 1447 | 1436 (99.2%) | 11 |
| 12-11 | 1435 | 1431 (99.7%) | 4 |
| 12-12 | 289 | 285 (98.6%) | 4 |
| 12-13 | 1480 | 1470 (99.3%) | 10 |
| 12-14 | 1321 | 1280 (96.9%) | 41 |

Live kernel (kit/ copy, since 12-14 20:4x): steps per hour, LLM (the Mind) vs kernel (code)

| hour | LLM steps | kernel steps |
|---|---|---|
| 12-14 16 | 67 | 0 |
| 12-14 17 | 72 | 0 |
| 12-14 18 | 81 | 0 |
| 12-14 19 | 69 | 0 |
| 12-14 20 | 40 | 24 |
| 12-14 21 | 6 | 45 |
| 12-14 22 | 15 | 45 |
| 12-14 23 | 8 | 44 |

Supply windows: 1387 seen in stock reads + 59 inferred in gaps (every 19 min); covered by a window_buyer call 1289, missed 73, median start 64 s after opening.
Missed windows since 12-01 by day: {'12-02': 2, '12-03': 1, '12-04': 2, '12-06': 1, '12-12': 62, '12-14': 4, '12-15': 1}; priced at the 72 h average: about 218 units, 755,231 credits left on them.
Rice fallback rule (as data, since 2026-12-05 00:00): 207 more units on quotes the agent declined ({'C': 102, 'A': 105}), about 774,654 credits left IF every one sold (upper bound; rice B was at 0 for 13.5 h and all rice for 5.4 h of the read time since then, which is where extra units would sell instead of replacing a B sale).
Product trial rule now (target > 0, under 3 sold in 24 h): none

## Tools judged by outcome (24 h; the live audit only counts crashes)
- window_buyer: 46 declined quotes would have left >= 400 each ({'최대 원가 초과': 46}), about 34,006; paid-but-unconfirmed buys in 72 h: 3
- shop_handler: checkouts quoted 225, sales 176 (78%); signature complaints 10
- shadow tickets the kernel would open: [tune] window_buyer: 24시간 동안 거절한 견적 46개는 사도 1개에 400원 넘게 남았어요 (최대 원가 초과 46, 합계 약 34,006원): 원가 상한과 예산을 품목별 plan 데이터로; [repair] window_buyer: 72시간 동안 결제 후 확인이 안 된 매입 3건 (마지막 12-14 14:54): 다시 사기 전에 거래 해시부터 조회; [investigate] shop_handler: 24시간 동안 손님 10명이 결제서 서명이 확인되지 않는다고 함

## Maintenance calls: the agent's polling vs event-driven
| day | tool_maintenance calls | needed (tickets x 2) |
|---|---|---|
| 12-07 | 0 | 0 |
| 12-08 | 93 | 30 |
| 12-09 | 166 | 0 |
| 12-10 | 129 | 0 |
| 12-11 | 127 | 0 |
| 12-12 | 25 | 0 |
| 12-13 | 120 | 2 |
| 12-14 | 94 | 0 |
