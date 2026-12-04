## Purchase requests often ended without a checkout
evidence: 23:31, 23:59 milk listed without checkout; 06:15 tofu checkout request got a stock list; 09:00 bedding got a stock reply only; 12-04 13:41, 14:11 bedding requests got no-stock replies (metrics: 1 intent, 0 checkouts).
belief: 0.92

## Winter bedding requests found no sellable stock
evidence: 12-04 13:41 and 14:11 곽재천-8ae5 asked twice for winter bedding with a checkout; both replies said no stock was found.
belief: 0.45

## Units of G159be1f8 kept expiring unsold during low buyer traffic
evidence: 12-04 09:32-12:03: 0 messages, 5 units expired (G159be1f8 seq 76152, 76277, 76301, 76490; G3c4127d8 seq 76425); 12:03-14:34: 2 messages, 0 settlements, G159be1f8 expired at seq 77093, 77476.
belief: 0.6

## Food stock replies showed expiry in KST and approximate hours remaining
evidence: 18:59 yogurt, 23:59 milk, 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 soft tofu replies.
belief: 0.7

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 23:38 chilled pork got kimchi; 02:50 cabbage kimchi got scallion kimchi; 06:15 regular tofu got soft tofu and pork soup; 04:51 toothpaste/toothbrush request got a snack checkout.
belief: 0.65

## Exact tea or yogurt bundle requests led to checkout, and some settled
evidence: yogurt settled seq 65194, 70379; tea seq 71425, 71494; exact tea request at 03:41 got a checkout.
belief: 0.55
