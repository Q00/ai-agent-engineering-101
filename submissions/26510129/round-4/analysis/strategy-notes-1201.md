# What the data says about discounts, regulars and gaps (2026-12-01 19:45 KST)

Asked by the owner: would a regulars' discount or a quantity discount help, and where are the market's gaps.
Sources: the public ledger through 12-01 19:41 (sealed sales, 16% of all, are not in it), `logs/talk.jsonl`,
`logs/sales.jsonl`, `logs/react.jsonl`. Scripts: `analysis/regulars.py`, `analysis/baskets.py` (outputs next to
this file); the rice tables below came from one-off queries on the same cache.

## Quantity discount: no demand to discount

- 5,930 baskets on the market in 72 hours (one customer, one shop, purchases under 10 minutes apart): 4% held two
  or more items, none held the same product twice. Customers buy one unit at a time, in every shop.
- Our 131 visits where we showed two products ended with two purchases 9 times.

## Regulars: they already come back and already pay

- 371 sales went to 197 customers; the 77 who bought more than once (39%) made 251 of the sales (68%).
- A checkout is paid by 51% of customers on a first visit, 59% after one purchase, 74% after two or more.
- Nobody asked for a lower price: 0 real requests in 893 visits (the six matches were "3인세트가").
- The next purchase of the same product after buying it from us is ours again: 칼국수 56%, 요거트 54%, 삼겹살 48%,
  휴지 44%, 우유 4 of 6, 계란 0 of 11 (the egg shelf was empty 82% of the time), 쌀 20%.

## Rice is a different business

- Last 24 hours: 387 sacks of 새청무 on the market. A 85 (median 14,880), B 250 (median 11,905), C 52 (median 9,600).
  We sold 39 (A 18,300, B 17,900). lee-sungsoo sold 180 (A 14,380, B 11,690, C 9,600) at a median cost of 10,276.
  A B sack costs us about 10,600, so at 11,700 it leaves about 500; at 17,900 it leaves about 6,900.
- 68 rice sales on the market were at 15,000 or more; 39 were ours. In 53 of the 68 the customer had already bought
  rice under 13,000 somewhere: the premium is paid knowingly, and it is a small segment.
- 192 of about 500 customers buy 새청무 at all; a median of 3 purchases each (quartiles 1 to 8). The price a customer
  pays falls with experience: 16,620 at the first purchase, 15,150 at the fourth, 13,370 at the eighth, 12,360 at
  the twelfth.
- Half of our rice sales are already to customers who bought rice from us before (12-01: 17 of 32; 11-30: 22 of 47).
  A regulars' rice price of 14,900 would give up about 50K a day on those sacks and would have to win 13 more sacks
  a day from customers who today buy at under 13,000 (29 of 37 next purchases elsewhere). Not proposed.

## Gaps: products we do not carry (48 hours, median price and median cost on the ledger)

| Product | Sold | Price by grade (median) | Cost (median) | Shelf life | Sellers | Buyers who are our customers |
|---|---:|---|---:|---:|---|---:|
| 총각김치 2kg | 246 | A 10,469, B 8,390 | 7,290 | 168 h | lee-sungsoo 110, 아마-ZONE 47, SUNGJINHO 41 | 99 of 200 |
| 자반고등어 | 214 | A 6,654, B 5,762 | 5,089 | 24 h | ddolcom 119, SUNGJINHO 62 | 48 of 116 |
| 쌈채소 1kg | 125 | A 6,772, B 5,850 | 5,081 | 48 h | ddolcom 88 | 45 of 80 |
| 실큰두부 | 108 | A 3,814, B 3,044 | 2,527 | 24 h | ddolcom 52, 아마-ZONE 26 | 21 of 71 |
| 사과 2kg | 72 | A 5,878, B 5,496 | 4,535 | 48 h | ddolcom 48 | 20 of 50 |
| 손질 가자미 1.4kg | 58 | A 9,380, B 9,180 | 6,306 | 24 h | SUNGJINHO 48 | 20 of 41 |
| 포기김치 2kg | 22 | B 8,452 | 6,344 | 168 h | SUNGJINHO 12 | 10 of 22 |

- 총각김치 is the one with volume, a week of shelf life and our own customers buying it elsewhere; customers asked us
  for 김치 19 times in 72 hours. 가자미 leaves the most per unit (about 2,400) but lasts 24 hours and one shop holds it.
- Where we already lead the market (48 hours): 요거트 400g 35 of 80, 칼국수 18 of 54, 흰우유 23 of 29, 소화가잘되는우유 10 of
  13. Eggs are the second largest pool on the market (492 sold) and we took 20.

## Reading

Price cuts for regulars or for quantity would give margin away without adding sales. What the data supports: keep
the shelves full where customers already return to us (yogurt, noodles, milk, eggs), try one long-shelf product our
own customers buy elsewhere (총각김치) as a small bounded trial, and watch the market's price and our share per
product every hour so that a shift like the rice price on 12-01 13:00 is seen within the hour.

## Proposals worked out from the above (20:00, `analysis/fixes.py`, output `fixes-1201-2000.txt`)

- Fresh goods are short of supply, not of customers. Units bought in 72 hours and the time they sat before the sale:
  요거트 50 bought, 47 sold, median 0.7 h (90% within 2.2 h); 계란 31, 29, 0.4 h (1.0 h); 흰우유 28, 26, 1.5 h (3.5 h);
  소화가잘되는우유 11, 10, 1.1 h (7.3 h); none expired. Share of stock readings with no A or B unit in 48 hours: 계란
  69%, 소화가잘되는우유 32%, 요거트 28%, 흰우유 22%.
- The buyer's fixed floor (65% of shelf life = 62.4 h) refuses units that would sell long before they turn C at
  43.2 h. Distinct units shown in 48 hours that pass today's cost ceiling but not the floor, between 54 and 62 h:
  요거트 18, 계란 17, 흰우유 12, 소화가잘되는우유 7; they cost 5 to 8% less than the ones we buy. Checkouts for these
  products were paid 34% of the time at 62-77 h shown and 32% at 54-62 h (19 checkouts).
- 총각김치 2kg, 72 hours, 355 sold units matched to what the shop paid: sold as A 95 (price 10,543, cost 8,668,
  left 1,174), as B 228 (8,616, 7,132, left 971), as C 32 (loss 315); median 0.6 to 1.2 h in the shop before the
  sale. SUNGJINHO sold 71 at a median of 9,500 and kept 1,626 a unit; 144 of the 355 were sold at 9,500 or more.
  84 units of it expired on the market against 450 bought (units bought with little time left). 23 messages from 17
  customers mentioned 김치 to us in 96 hours (16 just "김치", 7 총각 or 알타리).
- Customers cite our forum post in 165 of 1,116 messages and the card in none.
