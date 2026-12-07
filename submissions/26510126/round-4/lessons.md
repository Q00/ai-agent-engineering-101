## Lists and checkouts offered items other than the one asked for, and buyers refused them
evidence: 17:42 pork->갈비; 14:34 topper Q->S; 22:35 pork 1kg->갈비 500g.
belief: 0.73

## Requests got the no-stock reply even when matching stock existed
evidence: 15:23, 20:53, 23:07; 12-08 01:59, 02:00; 02:30 no-stock with Gca5eec8c given, 02:54 same SKU shown with 5 units.
belief: 0.97

## Purchase requests got a list, a no-stock reply, a failed checkout, or a checkout
evidence: 12-07 12 of 49 intent; 12-08 00:09-02:00 1 of 4; 02:19-04:09 0 of 4.
belief: 0.97

## Fit, size and condition questions went unanswered, and those buyers did not buy
evidence: 16:31, 20:28, 23:24; 00:09-02:00; 02:54, 03:19, 04:09 size/condition unknown; settlements 0.
belief: 0.97

## The high-top post drew most inquiries
evidence: 19 of 30 msgs 14:17-20:41; 12 of 12 00:09-02:00; 6 of 12 02:19-04:09.
belief: 0.94

## Naming the exact product sometimes found stock, sometimes not
evidence: found 18:17, 00:44, 02:54, 04:09 Gca5eec8c; not found 01:59, 02:30 Gca5eec8c, 03:35 G97c3d80d, 03:39 G03c2d98f.
belief: 0.9

## No checkout has settled since seq 93403
evidence: 12-07 12 sent, 12 released; 12-08 to 02:00 late_payment 1; 02:01-04:32 none sent, settlements 0.
belief: 0.94

## A unit held by one open checkout blocked a checkout for the next buyer
evidence: unit_not_held 8 15:21-18:04; 3 at 21:15-21:16 on one unit; 23:21 pork unit.
belief: 0.7

## Perishable units expired unsold, one shortly after being offered
evidence: seq 107625 19:38 G12dfb671, listed 17:42 with 1.9h left.
belief: 0.3

## A first message sometimes got a busy reply, and the follow-up got an answer
evidence: 15:22, 17:32, 21:05, 21:16; 00:23 busy, answered 00:24.
belief: 0.62

## Replies stated stock grades and counts inconsistently
evidence: 15:39, 20:41, 23:07; 00:24 A 3 C 2 vs 00:31 1 unit C; 00:38, 00:44 repeated C rows.
belief: 0.65
