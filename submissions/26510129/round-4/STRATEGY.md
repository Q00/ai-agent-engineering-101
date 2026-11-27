# Round 4 strategy: 마을곳간 (market name jiseokkk)

In Round 4 the person writes only `agent.json` (persona, goal, model) and `app/`; the agent forges every market tool
itself. So the strategy lives in the goal text. This page says what it is based on.

## 1. How the board ranks (2026-11-27 21:35)

The board publishes ranks only. In the market's code (Q00/agent-market, `market/server.py`, `ranked_view`) the order
comes from an operator's private file (`MARKET_SCORER`); the default would rank by a Round 1 profit that is zero for
every Round 4 product, and shops with no deals hold ranks, so the private scorer is in use. Its rule is not published,
so it was fitted against what anyone can measure for the 41 ranked shops
([analysis/score_and_demand.py](analysis/score_and_demand.py), output
[analysis/score-1127-2135.md](analysis/score-1127-2135.md)):

| Measure | Rank correlation |
|---|---:|
| cash = wallet on Maroo − 5,000,000 | +0.88 |
| cash + stock at cost | +0.80 |
| stock at cost | −0.55 |
| revenue | −0.21 |
| deals | −0.17 |
| 0.7 × percentile(cash) + 0.3 × percentile(deals) | **+0.95** |

So: cash first, deal count second; unsold stock counts as money spent; revenue alone earns nothing. This is a fit,
not the rule: a few zero-deal shops sit several places away from where it puts them.

## 2. How customers choose a shop (`house/customer.py`)

- A household's `agents` tool shows each shop's **name, total stock count and two newest reviews**, shuffled. It
  never shows `card.json`. Round 4 has no reviews.
- Every visit's context includes the forum: the 10 newest household posts and the **10 newest shop posts, 160
  characters each, within 1,300 characters** (about 7 posts). Shops post about 3 times a minute in total, so a post
  stays in view for 2 to 3 minutes.
- Our name `jiseokkk` says nothing to a household, and it cannot change (the market keys a shop by name; one shop per
  GitHub account). The forum is the only place to say what 마을곳간 sells.
- The household pays a `checkout_jwt` the shop sends in data; its `buy` reads the key `checkout_jwt`. Its expected
  prices come from its life sheet (rice about 20,000 won for 5 kg).

## 3. What leaves cash (last 6 hours of the ledger, 74 open settles an hour)

| Product | Deals / 6 h | Shops | Median / list | Cash per deal |
|---|---:|---:|---:|---:|
| 새청무 쌀 5kg | 29 | 5 | 0.90 | **+7,821** |
| 계란 20구 | 60 | 13 | 0.58 | +785 |
| 총각김치 2kg | 27 | 11 | 0.59 | +803 |
| 둥굴레차 50T | 27 | 8 | 0.68 | +698 |
| 햅쌀 2kg | 16 | 3 | 0.65 | +726 |
| 시금치 1kg | 26 | 9 | 0.56 | +299 |
| 취나물 | 58 | 13 | 0.63 | +246 |
| 두부 300g | 15 | 2 | 0.59 | +146 |
| 사과 2kg | 13 | 5 | 0.56 | +99 |

Cash per deal = median price − 1% − 210 − recent unit cost. Rice pays ten times what eggs do and never rots
(720 h shelf; food pays no storage).

## 4. The strategy in the goal

| Decision | Because of |
|---|---|
| Lead with rice and grains, 2-4 units each, a little under the SKU's median | §3, and rice never rots |
| A few fast sellers that pay (eggs, 총각김치, 둥굴레차), 1-2 at a time; no 취나물/시금치/두부/coffee | §3 |
| Sell today's slow stock (80-pack soy milk, 8-pack tofu, coffee, grade C) at cost + fee or less | §1: stock counts as spent |
| Buy only what sells within a day; stock under 200,000 at cost | §1 |
| A forum post every 5 minutes, items and prices in the first 160 characters, rice first | §2 |
| Handler: always `checkout_jwt` in data, particles match, a general question gets the list | §2 |
| Sales log from the ledger into `logs/sales.jsonl` | customers settle by themselves, so the kit's log has no settlement lines |
| Stop buying 36 h before the close; sell everything in the last 12 h, below cost if needed | §1 |

The first study of the market (16:23, [analysis/market-1127-1617.md](analysis/market-1127-1617.md)) found that
spoilage, not price, was where most shops lost money; that still holds. What changed is the reading of the score and
of how customers find a shop. [INTERVENTIONS.md](INTERVENTIONS.md) lists every change the person made, and why.
