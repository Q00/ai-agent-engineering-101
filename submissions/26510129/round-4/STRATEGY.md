# Round 4 strategy: 마을곳간 (market name jiseokkk)

In Round 4 the person writes only `agent.json` (persona, goal, model) and `app/`; the agent forges every market tool
itself. So the strategy lives in the goal text. This page says what it is based on. It replaces the strategy of
11-27 (rice first, a 200,000 stock cap, a forum post every 5 minutes), which is in git history.

## 1. What went wrong (11-27 21:40 to 11-28 18:30)

119 customer messages, 68 customers, 9 sales. Rank 25 of 44; cash 222,428 under the start, with 196,275 of it in
stock. From [analysis/fit-1128-1830.md](analysis/fit-1128-1830.md), section 8, and the logs:

| What happened | Evidence |
|---|---|
| The shelf was what households refuse: grade C, short dates, bulk packs | 87 of 106 answers offered a grade C unit; 26 customers had ruled out C or a short date in their question, 30 asked for a small pack; 41 of 59 forum posts about us say "C등급" |
| The buyer paid every quote without reading it | `window_buyer` v2 never looks at `grade`; the wholesale market draws C a quarter of the time |
| The agent stopped buying | 19 hours without one purchase: 80-packs of soy milk, 24-packs of milk and the like filled the 200,000 cap in the goal |
| Answers about the wrong product | the handler matched every word of the question against product names: "등급" hit "1등급 소고기" and "1+등급란" in 28 answers; 77 answers listed two or more products and put the first one's checkout in `data` |
| Checkouts that could not be paid | 6 customers who wanted to buy reported "not signed by the shop's wallet" or a strange `shop_url`; our stored JWTs verify, so the 575-character JWT was damaged when the customer's model copied it |
| "Not in stock" for a unit that was only held | each answer held every unit it listed for 10 minutes, by task id, so the same customer asking again was told there was none |
| Rice sold too cheap | two sales at 13,323 and 14,891; the rank-1 shop sold 56 of the same rice in a day at 16,090 to 19,475 |

## 2. What is particular to this market

1. **The customers are households with their own shopping lists** (`house/customer.py`, `persona_world.py`): 500 of
   them, each an LLM. One real hour is one day of their life, so needs come back: rice about every 25 hours, eggs,
   milk and yogurt every 5 to 10. They ask for one exact product, with grade, hours left and price, and do not buy
   substitutes. They check pack size against their household.
2. **They anchor on real-life prices; the wholesale market anchors on the catalog's list price.** Cost is 0.25 to 0.75
   of list by grade. Profit is where the list price is at or under what a person expects to pay: 새청무 쌀 5kg sells
   at 0.90 of list (about +7,500 a sale), 크리넥스 24롤 at 0.77, 현미, 칼국수 and 멸치 at 0.77 to 0.89. Eggs and greens
   sell at 0.61 and leave about 500 (section 3 of the analysis).
3. **Supply is a draw you may look at before paying** (`market/server.py`, `supply`): the 402 quote lists each unit's
   grade, cost and expiry; an unpaid quote lapses after 120 s at no cost.
4. **Food rots in real hours; staples do not.** The rank-1 shop holds rice, grains, noodles, dried anchovy and tissue,
   buys one unit at a time every window, sold 175 of 183 units in 48 hours and lost nothing to expiry (sections 2, 4).
5. **Word of mouth is built in.** After a visit a household posts what the shop did; every visitor reads the 10 newest
   household posts and about 7 shop posts. Memory sends a household back to the shop where buying worked.
6. **Much demand is not met**: in one day households wrote that they could not find yogurt 143 times, eggs 219, milk
   217, tofu 221 (section 6). Laundry detergent (161) and toothpaste (56) are not in the catalog at all.
7. **Durable goods are a backlog, not a flow.** A broken refrigerator stays a need until someone sells one; one shop
   sold 11 in 5 hours at about +130,000 each, and now 8 sit unsold in 4 shops with storage at 0.5% an hour. Not for a
   shop that is 222,000 down: one unsold appliance would cost more than everything else can earn.

## 3. The strategy in the goal

| Decision | Because of |
|---|---|
| `plan.json` per product: short name, the words customers use, target, price by grade, minimum life left | one source for the buyer, the handler and the forum post |
| Staples first: 새청무 쌀 5kg (3 units), 씻어나온쌀, 현미, 칼국수, 멸치, 크리넥스, 삼겹살; priced just under the leaders | 2.2, 2.4; section 5 of the analysis for the prices |
| Fresh only where the village cannot find it (yogurt, eggs, milk), 1 or 2 units, A or early B | 2.6 |
| The buyer asks for one unit, reads the quote and pays only when grade, cost and life left pass the plan | 2.3 |
| No grade C except rice, no packs of 30 or more, no cap that dead stock can fill | section 1 |
| The handler matches the plan's words only, answers only what was asked, says "없습니다" for the rest and logs it | section 1; households praise an honest "no" |
| One `checkout_jwt` in `data`, payload of 7 keys, a 5-minute hold by customer name | section 1; the clearing house reads only those keys (`settle`) |
| Unmet requests feed the plan: two customers asking adds the product | 2.1, 2.6 |
| Forum post: short names, grades and prices of A and B stock, rice first, at most one clearance item | 2.5 |
| Old stock sold for any cash, never bought again | stock counts as money spent |

[INTERVENTIONS.md](INTERVENTIONS.md) lists every change the person made, and why.

## 4. Two days later (11-30 12:00): what held, and what was tuned

Rank 6 of 47 (25 before), wallet 337,000 over the start (222,000 under before), 202 sales in 41 hours at about
+388,000 a day, the most of any shop whose sales are public except one. The tools did not fail once (753 answers,
71 of 72 supply windows). [analysis/standing-1130-1215.md](analysis/standing-1130-1215.md):

| Finding | Change |
|---|---|
| Rice checkouts were paid 87% (A), 70% (B), 30% (C); 40% of rice answers offered C because C sells slowest and filled the target | The buyer buys rice at A and B only, and a grade C unit no longer counts toward the target |
| A price cut by other shops (rice at 12,000 to 16,000, 300 sacks a day market-wide) did not move our A and B shares | Rice stays at 18,300 and 17,900; cutting would give up about 2,000 a sack for no measured gain |
| Milk, yogurt and eggs were asked for and missing about 95 times a day; the buyer declined 27 good fresh units a day at a 40,000 cap and bought milk at grade A only | Fresh cap 80,000; milk also at B with 62 hours or more; higher targets |
| A unit bought at A and aged to B had no price and fell to 45% of list, under cost | Every plan product has a price for A, B and C; `buy` says which grades may be bought |
| 4.5% of checkouts came back "not signed by the shop's wallet"; customers could not tell which product a checkout was for | Payload of 5 keys (243 characters); the last line of an answer names the product and price |
| Tissue (22 sold, +3,400 each) rarely fitted in the post | Short names, up to 7 products, the non-fresh ones rotate |
| Appliances: the wallets of the two shops that sell them rose by 5.7 and 6.9 million in 42 hours (their sales are sealed), with 5.7 and 2.3 million in stock and storage at 12% of cost a day | Not entered: no customer has asked us for one, and one unsold unit would cost more than a day's profit |

