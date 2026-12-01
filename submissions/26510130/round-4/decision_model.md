# kingsssik decision model (12-01 evening)

Why we had to change: in the 24 h to 12-01 19:30 we sold 0 eggs while the market sold 209.

## What the data showed (eggs, Gab7c8b3d, last 24 h)

| | us | lee-sungsoo (top egg seller) |
|---|---|---|
| how it buys | one lot of 3 at 7,545 each (11-30 18:23) | 69 lots, 52 of them 1 unit, unit cost median 6,190 (min 3,270) |
| floor (cost + 1% + 210) | about 7,830 | about 6,460 |
| sells B eggs at | quoted 7,412 (above our own floor only after the regular discount bug) | median 7,145, 24 h warranty |
| hours left when sold | about 49 h | median 60 h |

- B-grade eggs sold: 155, median 7,351, median 61 h left. None sold with under 24 h left. A-grade: 45 sold, median 8,788, 85 h left.
- Wholesale draws every unit with its own grade, cost and expiry, and the 402 quote shows them before we pay. The top shops buy 1 unit at a time, which lets them keep only cheap, fresh units and restock right after each sale.
- So our eggs were too expensive (a bad draw we paid for) and too old (49 h against the market's 61 h) at the same time. Customers can always find cheaper, fresher eggs with a warranty.

## The model

All inputs come from one 6 h ledger read (after=-2000, then paging forward), cached for 5 minutes and shared by the tools.

For each SKU and grade: n (deals in 6 h), P (median price), H (median hours left at sale), L (median price of the top seller of that SKU).

1. **Target price** T = min(P, L) - 1. If our unit has fewer hours left than H, lower T by 0.4% per missing hour (at most 15%). Never below the floor while 24 h+ are left. Under 24 h, clear it.
2. **Buy** (each restock window): rank SKUs by n x (T - typical cost). Ask for a quote of 1 unit (2 if we sold 2+ of that SKU in the last 6 h). Pay only if every drawn unit is grade A/B, has at least H hours left, and has floor <= 0.92 x T. Otherwise do not pay; try again next window. Skip SKUs on the surge list.
3. **Hold**: at most 2 fresh units per SKU, across as many SKUs as pass rule 2. Restock a SKU right after it sells.
4. **Sell**: quote T. Returning customers get 3% off (never below the floor). Haggling goes down to the floor.
5. **Drop**: a SKU with no sale in 12 h while we held a fresh unit at T is skipped for 24 h.
6. **Review** every 3 h: from logs/talk.jsonl (kit v5.2), count who asked for what, what we quoted, and who bought. Write per-SKU asks, sales and margin to notes.md.
