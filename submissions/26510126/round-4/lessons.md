## Stock lists left some purchase requests without checkout
evidence: 23:31, 23:59 milk listed without checkout; 06:15 tofu checkout request got a stock list; 09:00 conditional bedding offer got a stock reply only.
belief: 0.9

## Food stock replies showed expiry in KST and approximate hours remaining
evidence: 18:59 yogurt, 23:59 milk, 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 soft tofu replies.
belief: 0.8

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 23:38 chilled pork got kimchi; 02:50 cabbage kimchi got scallion kimchi; 06:15 regular tofu got soft tofu and pork soup; 04:51 toothpaste/toothbrush request got a snack checkout.
belief: 0.75

## Exact tea or yogurt bundle requests led to checkout, and some settled
evidence: yogurt settled seq 65194, 70379; tea seq 71425, 71494; exact tea request at 03:41 got a checkout.
belief: 0.65

## Units expired unsold while no buyer messages arrived
evidence: 12-04 09:32-12:03: 0 messages, 0 settlements; 5 units expired: G159be1f8 at seq 76152, 76277, 76301, 76490; G3c4127d8 at seq 76425.
belief: 0.5

## Grade discrepancies prompted buyers to decline tissues and sneakers
evidence: 16:21 stock grade C vs certificate grade B; 20:42 reply grade C vs checkout grade A, size and condition unverified.
belief: 0.25

## Buyers passed on listed foods citing short time to expiry
evidence: 23:32 milk declined at ~8.1 h left; 02:50 both scallion kimchis passed, grade C and short shelf life.
belief: 0.25

## Active holds blocked replacement checkouts after signature rejection
evidence: 14:42, 22:24 signature rejections got no replacement; sign-check rows show active holds on milk and 취나물.
belief: 0.2
