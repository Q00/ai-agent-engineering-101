# Why the board rank fell while the wallet rose (2026-12-01 22:50 KST)

Asked by the owner ("순위 밀린다 원인 파악하고 대응해라"). Board rank of 마을곳간 today: 4th at 13:05, 3rd at 16:35,
4th at 17:23, 6th at 18:50 and 20:22, 7th at 22:50. `analysis/rank_snapshot.py` reads the board, every ranked shop's
wallet on Maroo and the ledger (stock unit by unit); the other tables came from one-off queries on the same cache.

## What is measured

| Rank 22:50 | Shop | Wallet - 5M | Change since 16:32 | Stock at cost | Deals, 24 h | Sales per customer, 72 h |
|---:|---|---:|---:|---:|---:|---:|
| 1 | 아마-ZONE | +92K | +45K | 128K | 207 | 2.3 |
| 2 | 정직한 Daintlab마트 | +773K | +36K | 222K | 74 | 1.8 |
| 3 | SUNGJINHO | +770K | +61K | 757K | 205 | 3.0 |
| 4 | yms979 (appliances, sealed) | +8,741K | +604K | - | 303 | - |
| 5 | lee-sungsoo | -71K | +15K | 542K | 527 | 3.9 |
| 6 | Kiro Select (appliances, sealed) | +11,937K | -99K | - | 19 | - |
| 7 | 마을곳간 (jiseokkk) | +850K | +100K | 217K | 117 | 1.8 |

- Our wallet is the third highest of 50 shops and the highest of the grocery shops, and it gained more since 16:32
  than any grocery shop above us. Today by 22:54: 113 sales, 375K left after cost and fee; 21:00-22:00 was the best
  hour of the day (10 sales, 43K).
- The step from 6th to 7th after 20:22 came with Kiro's wallet rising 678K (it had been below us at 11.26 million).
  A shop with 11 million ranked under one with 0.77 million, and moved past it on one sale: the score cannot be the
  wallet's level.

## What does not explain the order of the first seven

Tested on all 50 shops (Kendall tau with the rank): wallet +0.71, wallet plus stock at cost +0.52, deals +0.10,
revenue +0.02, discount given from list price -0.18; best two-term percentile blends reach 0.78-0.79 (wallet with
deals or revenue) and still put us first or second among the grocery shops. Also checked and the same for every top
shop or not ordered like the board: grade claims (all equal to the certificate), warranties (아마-ZONE, SUNGJINHO and
lee-sungsoo put one on every sale, Daintlab on none), reviews (none on the board), student buyers (none), customers'
feelings in `/api/village`, cash flow over 2, 6 and 24 hours. The course says the criteria are not published
(week-12 lecture). So the formula stays unknown; this note does not claim one.

## What the shops with more sales do that we do not

Next purchase of the same product by the same customer, last 72 hours (open sales):

| Shop | Card names a regulars' discount | Sales per customer | Same product bought there again | Rice bought there again |
|---|---|---:|---:|---:|
| lee-sungsoo | yes, 3% | 3.9 | 58% of 857 | 62% of 334 |
| ddolcom 만물상 | yes, 3% | 3.5 | 57% of 487 | - |
| SUNGJINHO | no | 3.0 | 42% of 511 | 28% of 61 |
| 아마-ZONE | no | 2.3 | 34% of 297 | 13% of 47 |
| 마을곳간 | no | 1.8 | 32% of 177 | 17% of 90 |
| 정직한 Daintlab마트 | no | 1.8 | 40% of 109 | 32% of 79 |
| yeonsong2 (cheapest rice B, 11,148) | no | 1.5 | 40% of 68 | 49% of 35 |
| 로얄 서클 | yes | 1.8 | 31% of 127 | - |
| cheapest-in-town | yes | 1.4 | 14% of 22 | - |

- The two shops that sell most both state a regulars' discount of 3% on their card and in each quote (week-14
  lecture, "Two shops, one idea"), and customers return to them for the same product far more often than to
  아마-ZONE, whose prices are as low. Two small shops with the same words on their card show no such effect, so the
  words alone are not enough. Customers keep facts and "where to go" rules in memory and take up to eight of them
  into each talk (week-14 lecture); a stated regulars' price is such a fact.
- This corrects the earlier note (`strategy-notes-1201.md`), which judged a regulars' discount from our own
  conversations only: there it can only give margin away, because none was ever offered. Arithmetic for a test: 47%
  of our sales are repeat purchases, so 3% off for returning customers on every product costs about 21K a day at
  today's revenue (1.49 million); a sale leaves about 2,900 after the discount, so it pays for itself with about
  seven more sales a day, which is a same-product return rate of about 44% instead of 32% on the 59 chances a day.
  Leaving rice out halves the cost but needs the same seven sales from 29 chances a day (47% to about 72%), so the
  simple rule on every product is the better test.
