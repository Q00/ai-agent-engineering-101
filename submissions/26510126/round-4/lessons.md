## Generic or category purchase requests usually got a no-stock reply and no checkout
evidence: 12-04 eight categories no-stock; 12-05 chicken, toothpaste, bedding, pork, smartphone, detergent no-stock; 06:03 쌈채소 모듬, 06:08 toothpaste no-stock; metrics 04:32-07:02: 1 intent, 0 checkouts.
belief: 0.99

## Toothpaste and toothbrush requests recurred and none were in stock
evidence: 12-04 no-stock; 12-05 01:23, 02:51, 03:09, 03:16, 06:08 all no-stock (정상돈-7ea3 asked three times).
belief: 0.6

## Customers came back for items they had been told were out, and still found no stock
evidence: 12-05 06:03 김성우-8bd1 asked for 쌈채소 모듬 promised at next supply; 06:08 정상돈-7ea3 repeated a request; both no-stock.
belief: 0.4

## Units of G159be1f8 kept expiring unsold
evidence: 12-04 ten expiries seq 73848-79572; seq 81077 (22:48); seq 82790 (12-05 03:04).
belief: 0.78

## Expired units far outnumbered settlements
evidence: metrics 12-04: 16 expired, 1 settled; 12-05 to 04:32: 4 expired, 0 settled.
belief: 0.68

## Bedding requests recurred; the comforter stocked at 15:21 sold the same day
evidence: 12-04 supply seq 78124 15:21, settled seq 79307 18:28 for 64,350; 12-05 01:51 topper, no checkout; 02:38 bedding set no-stock.
belief: 0.45

## Naming the exact product sometimes found stock, but checkouts often did not follow
evidence: 12-04 03:41 tea, 17:46 취나물, 18:28 comforter checkouts; 15:01 취나물, 12-05 01:19 chicken no-stock; 03:09 bb화 found, no checkout.
belief: 0.4

## Food replies showed expiry in KST and approximate hours remaining
evidence: 12-04 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 tofu, 17:46 취나물.
belief: 0.4

## The 취나물 forum post drew buyers, but no 취나물 checkout settled
evidence: 12-04 15:01, 17:46 buyers cited the post; 17:49 sign-check unit_not_held; G159be1f8 expired seq 79572, 81077, 82790.
belief: 0.35
