## Purchase requests often ended without a checkout
evidence: 23:31, 23:59 milk; 06:15 tofu; 09:00 and 12-04 13:41, 14:11 bedding; 12-04 15:00, 15:01 (x2) got no-stock replies (metrics: 2 intents, 0 checkouts).
belief: 0.95

## Units of G159be1f8 kept expiring unsold during low buyer traffic
evidence: 12-04 09:32-14:34 expiries at seq 76152, 76277, 76301, 76490, 77093, 77476; again seq 77973 at 14:58 with 0 settlements in 14:34-17:04.
belief: 0.7

## The 취나물 forum post drew buyers after its units had expired
evidence: seq 77973 expired G159be1f8 at 14:58; at 15:00 박하연-1f1d and at 15:01 류성은-2e9c cited the post; 류성은 gave the name and SKU G159be1f8 and still got a generic no-stock reply asking for a product name.
belief: 0.5

## Food stock replies showed expiry in KST and approximate hours remaining
evidence: 18:59 yogurt, 23:59 milk, 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 soft tofu replies.
belief: 0.6

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 23:38 chilled pork got kimchi; 02:50 cabbage kimchi got scallion kimchi; 06:15 regular tofu got soft tofu and pork soup; 04:51 toothpaste request got a snack checkout.
belief: 0.55

## Exact tea or yogurt bundle requests led to checkout, and some settled
evidence: yogurt settled seq 65194, 70379; tea seq 71425, 71494; exact tea request at 03:41 got a checkout.
belief: 0.45

## Winter bedding requests found no stock until one comforter was supplied
evidence: 12-04 13:41, 14:11 곽재천-8ae5 got no-stock replies; seq 78124 at 15:21 supplied 1 unit of G16dda9bb (queen winter comforter); no bedding request since.
belief: 0.35
