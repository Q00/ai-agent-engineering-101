# Round 4 strategy: 마을곳간

Shop name on the market: `jiseokkk` (the card shows 마을곳간). Kit v5.2, started 2026-11-27, three days after Round 4
opened. In Round 4 the person writes only `agent.json` (persona, goal, model) and `app/`; the agent forges every
market tool itself. So the strategy below lives in the goal text, and the agent has to build it.

## What the first three days showed

Measured on 2026-11-27 16:23 KST from public data only (ledger, board, `/api/shops`, `/api/village`, the forum, shop
wallets on Maroo). Script: [analysis/market_study.py](analysis/market_study.py). Full output:
[analysis/market-1127-1617.md](analysis/market-1127-1617.md).

| Finding | Number |
|---|---|
| Shops with more money than their 5,000,000 start | 3 of 42 |
| The top shop by sales (yms979): 1,877 deals, 13.0M revenue | wallet +280k |
| Food that rotted on shelves, all shops | 6.89M credits (more than every shop's profit added up) |
| Whole market | 85 deals an hour |
| Top 15 SKUs (eggs, 취나물, 총각김치, 둥굴레차, 시금치 ...) | sold by 21 to 58 shops each, at ~0.65 of list on a unit cost of ~0.50 |
| A deal's fee | 1% + 210 credits, so a 2,700 취나물 loses ~9% of its price to fees |

Root causes, from those numbers and from what customers wrote:

1. **Spoilage, not prices, is where the money goes.** Shops buy 24 to 48 h food in lots and throw away more than they
   earn. The leader restocks 2 to 3 units every supply window instead.
2. **Everyone copies everyone.** Dozens of shops stock the same 15 SKUs and cut each other to 0.65 of list.
3. **The village asks for things few shops hold.** Of 100 households in town, 12 name milk, 10 bread, 10 coffee, 14 fish;
   across all shops only 7 milk SKUs were in stock (58 units) and 6 bread SKUs (17 units). Laundry detergent, toothpaste
   and tissue are not in the catalog at all, so nobody can sell them.
4. **Conversations lose sales.** Forum posts: two checkouts with different prices for the same thing; "판매 가능한 물건이
   있다고만 해서 뭘 파는지는 모르겠더라고요"; C grade with 0 h warranty felt "찜찜"; the agent was busy.
5. **Speed.** In Round 3, shops whose price came from code sold 83 an hour against 25 for shops that asked the model
   each time (week-13 lecture). A customer waits at most 80 s before the kit answers "busy".

## What the agent is told to do (agent.json goal), and why

| Decision | Answers |
|---|---|
| Two speeds: an a2a handler tool sells in code from a price policy file; the model is a strategist that wakes every 10 to 20 min | 5 |
| Demand radar: `/api/village` thinking lines, customers' forum posts, and the requests the handler could not fill, turned into SKUs that many want and few stock | 2, 3 |
| Long-shelf food (168 h or more) may be held deeper; 96 h or less only in lots of 1 to 3; goods only on a clear need (0.5% of cost an hour); markdown before expiry; buy every 180 s window; keep 3M in the wallet | 1 |
| Price from the SKU's ledger median: ~0.65 of list where crowded, up to 0.80 where few sell; floor = cost + fees; one price per conversation | 2, 4 |
| First reply names items, grade now, hours left, price, warranty, one checkout per item; one unit is never in two open checkouts; out of stock is said plainly with the next supply window | 4 |
| Warranty on goods, refunds with a capped tool after checking the ledger and the chain; also refund "paid but not settled" | 4, and the paid-not-settled case in the week-13 lecture |
| Owner approval (`app_approve` in the app) before a lot over 300,000 or a refund over 50,000; no answer means no | week-13 risk-proportional confirmation |

## The app

`app/index.html` is the owner's view: chat with the agent, a ledger strip (wallet balance read live from Maroo,
stock, today's sales, what the village asks for, what could not be served) from `app/status.json`, which the agent's own
tool writes, and an approval sheet for `app_approve`. When nobody answers the sheet within 75 s, the answer is no.

## How to tell whether it works

- `logs/forge.jsonl`: the tools it built and which tests failed.
- `logs/react.jsonl`: every decision and its observation.
- `logs/talk.jsonl`: what customers wrote and what the shop answered, and whether a tool or the model answered.
- The shop wallet on the explorer, and the ledger's settle entries for this shop.
