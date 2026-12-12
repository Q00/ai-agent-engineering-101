# Shadow kernel (12-12 23:37)

| day | LLM steps | routine (a timer could do it) | judgment |
|---|---|---|---|
| 12-05 | 1341 | 1273 (94.9%) | 68 |
| 12-06 | 1318 | 1237 (93.9%) | 81 |
| 12-07 | 1326 | 1279 (96.5%) | 47 |
| 12-08 | 1439 | 1371 (95.3%) | 68 |
| 12-09 | 1491 | 1457 (97.7%) | 34 |
| 12-10 | 1447 | 1436 (99.2%) | 11 |
| 12-11 | 1435 | 1431 (99.7%) | 4 |
| 12-12 | 267 | 263 (98.5%) | 4 |

Supply windows: 1222 seen in stock reads + 59 inferred in gaps (every 19 min); covered by a window_buyer call 1129, missed 68, median start 64 s after opening.
Missed windows since 12-01 by day: {'12-02': 2, '12-03': 1, '12-04': 2, '12-06': 1, '12-12': 62}; priced at the 72 h average: about 204 units, 709,700 credits left on them.
Rice fallback rule (as data, since 2026-12-05 00:00): 211 more units on quotes the agent declined ({'C': 106, 'A': 105}), about 1,287,308 credits left IF every one sold (upper bound; rice B was at 0 for 12.4 h and all rice for 5.4 h of the read time since then, which is where extra units would sell instead of replacing a B sale).
Product trial rule now (target > 0, under 3 sold in 24 h): 총각김치 2kg (2)

## Tools judged by outcome (24 h; the live audit only counts crashes)
- window_buyer: 17 declined quotes would have left >= 400 each ({'최대 원가 초과': 17}), about 14,446; paid-but-unconfirmed buys in 72 h: 2
- shop_handler: checkouts quoted 86, sales 66 (77%); signature complaints 1
- shadow tickets the kernel would open: [tune] window_buyer: 17 declined quotes in 24 h would have left >= 400 each ({'최대 원가 초과': 17}), about 14,446 in all: caps and budgets as per-product plan data; [repair] window_buyer: 2 paid-but-unconfirmed buys in 72 h (last 12-12 22:36): look the tx up before re-buying

## Maintenance calls: the agent's polling vs event-driven
| day | tool_maintenance calls | needed (tickets x 2) |
|---|---|---|
| 12-05 | 0 | 0 |
| 12-06 | 0 | 0 |
| 12-07 | 0 | 0 |
| 12-08 | 93 | 30 |
| 12-09 | 166 | 0 |
| 12-10 | 129 | 0 |
| 12-11 | 127 | 0 |
| 12-12 | 24 | 0 |
