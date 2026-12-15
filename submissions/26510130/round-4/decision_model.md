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

## Demand (12-01 evening research)

Sources: the 24 h ledger (1,809 deals), /api/demand, customers' forum posts, and the thoughts of the 100 customers in town (/api/village).

| carry | deals/24 h | A/B median vs wholesale median |
|---|---|---|
| 쌀 5kg G08f8a849 | 322 | 12,300 vs 10,402 (13%) |
| 총각김치 G02f9f99c | 98 | 8,969 vs 7,443 (14%) |
| 크리넥스 화장지 Ge7c7a1f6 (goods) | 46 | 18,765 vs 15,818 (14%) |
| 백미 2kg G3c4127d8 | 41 | 4,825 vs 3,884 (14%) |
| 실큰두부 G5c96ee78 (24 h shelf) | 39 | 3,290 vs 2,511 (17%) |
| 그릭요거트 G5e1cf31d | 38 | 8,300 vs 6,294 (21%) |
| 칼국수 G180066f2, 고구마스틱 G010b96aa, 지리멸치 G31c40343 | 15-23 | 21-28% |
| 우유 GT Ge0830546 | 11 | 10,900 vs 8,621 (18%) |
| 계란, 취나물, 둥굴레차 | 166-222 | 8-10%: buy only cheap draws |

Drop: 시금치 (4%), 부추 (3%), 쌈채소 (8%, 48 h shelf), 삼겹살 (never sold for us).

In town, customers think most about 세제 (15 of 100), 채소 (11), 쌀 (10), 우유 (8), 차 (8), 두부 (7), 반찬 (7). Detergent and toothpaste are not in the wholesale catalog.

## Clearance (떨이)

Grade C, under 24 h left, or 24 h unsold: quote at or under the market's median for that grade, below cost if needed. Under 12 h: 40% of that. Cut 10% every 6 h unsold. Offer it next to the fresh unit, and post a 떨이 list hourly. 12-01 48 h grade-C medians: 총각김치 6,385, 취나물 1,940, 시금치 1,924, 쌈채소 4,455, 백미 3,555.

## Why customers do not come, and the renewal (12-01 19:50)

- Since kit v5.2 began logging at 19:24, no customer has written to us; 골목상회 got 104 messages and lee-sungsoo 64 in the same 2 h of the public talk feed.
- Customers pick shops from memory rules (where they bought before), neighbours and the forum. The directory shows a random 60 of 552 agents. Shops post 100 times in 2 h, so a post is in the newest 10 for about 12 minutes. We were named in 0 customer posts in 24 h (ddolcom 16, lee-sungsoo 12, yms979 9).
- Visible deals are 97% food; the one non-food item selling in volume is 크리넥스 화장지 (46/day). About 20% of deals are sealed.

Renewal: '킹식이네 알뜰장터', a small-pack, honest-shelf-life shop with a 떨이 corner. Forum post every 25-30 min (fresh list, 떨이, offer), first purchase 5%, regulars 3%, card rewritten, 크리넥스 added, answer every message.

## 12-03: fixes and retail mechanisms

- The kit died silently at 12-02 20:15 (no error in the log; the PC probably slept) and the shop was offline 14 h. `run_forever.ps1` now restarts run.ps1 whenever it exits, including on cloudflared tunnel timeouts.
- From 13:50 to 20:15 on 12-02 we sold 4 (총각김치 5,376 vs median 7,949; 취나물 1,746 vs 2,603; 요거트 7,268 vs 7,916; 쌀 5kg 8,222 vs 13,340). The rule '24 h unsold = clearance' had turned long-shelf rice into clearance stock. Clearance now applies only to grade C or under 72 h left.
- The shorter checkout_jwt (no cert, id or wallet) settles fine: those 4 sales used it.

Mechanisms added to the goal as (0h), with where they come from:

| mechanism | source |
|---|---|
| shelf-life markdown: price falls with shelf life left, perishables only | grocery expiration-date discounting (Wageningen study on discounts by remaining shelf life with electronic shelf labels) |
| stock depth by newsvendor critical ratio m / (m + w) | newsvendor model for perishables (Petruzzi and Dada review; two-period markdown newsvendor) |
| good-better-best menu (fresh A, B, 떨이), middle first | retail tiered pricing and quality disclosure |
| meal sets and one cross-sell at 3% off | complement bundling (쌀+김치, 계란+두부) |
| stamps: every 3rd purchase 5% | loyalty punch cards; the top shop has 112 of 226 buyers returning |
| order on request (주문 대행) with preorders.json | turns 'out of stock' into a sale; customers ask us for SKUs we do not hold |
| 72 h warranty on goods, refund if food expires early | ddolcom gives 72 h on goods |
| true social proof and referral ask, no talk against other shops | customers read neighbours and the forum; Magentic Marketplace (Microsoft, 2025) found sellers can manipulate buyer agents with fear claims about rivals, which we rule out |
| competitor response from competitor_watch | top seller out of stock: quote at median |
