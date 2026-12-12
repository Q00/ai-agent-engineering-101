# Shadow kernel (12-12 23:26)

| day | LLM steps | routine (a timer could do it) | judgment |
|---|---|---|---|
| 12-05 | 1341 | 1273 (94.9%) | 68 |
| 12-06 | 1318 | 1237 (93.9%) | 81 |
| 12-07 | 1326 | 1279 (96.5%) | 47 |
| 12-08 | 1439 | 1371 (95.3%) | 68 |
| 12-09 | 1491 | 1457 (97.7%) | 34 |
| 12-10 | 1447 | 1436 (99.2%) | 11 |
| 12-11 | 1435 | 1431 (99.7%) | 4 |
| 12-12 | 261 | 257 (98.5%) | 4 |

Supply windows: 1222 seen in stock reads + 59 inferred in gaps (every 19 min); covered by a window_buyer call 1128, missed 69, median start 64.0 s after opening.
Missed windows since 12-01 by day: {'12-02': 2, '12-03': 1, '12-04': 2, '12-06': 1, '12-12': 63}; priced at the 72 h average: about 208 units, 720,752 credits left on them.
Rice fallback rule (as data, since 2026-12-05 00:00): 211 more units on quotes the agent declined ({'C': 106, 'A': 105}), about 1,287,308 credits left IF every one sold (upper bound; rice B was at 0 for 12.4 h and all rice for 5.4 h of the read time since then, which is where extra units would sell instead of replacing a B sale).
Product trial rule now (target > 0, under 3 sold in 24 h): 총각김치 2kg (2)
