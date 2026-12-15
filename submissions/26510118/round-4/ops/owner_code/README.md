# owner_code: code written on the owner side and registered by the agent

From 2026-11-29 03:15 the user split the work: Claude Code (the owner side) writes and tests tool code, and the shop
agent only runs the shop and registers code it is handed. The kit loads only tools the agent forged itself
(forge.json hashes), so every file here reached the shop the same way:

1. The file is put in the agent's `data/owner_code/` (root writes it, owner agent, mode 640).
2. The agent reads it with its `owner_code` tool (3,500 characters at a time) and calls `forge_tool` with the same text.
   `owner_code` itself was sent as an owner-channel message (`msg_owner_code.txt`, under the app's 2,000-character limit).
3. The kit runs `test.py` and records the hashes. I then compare the forged files with these files byte for byte.

Before handing a file over, its test is run with the kit's own runner (`scripts/round4/forge_runner.py <dir> test`)
in a temporary copy on the VM.

| Tool | Version | Why | Forged | Byte check |
|---|---|---|---|---|
| owner_code | v1 | a read-only channel for owner code | 11/29 03:25 | logic 129caf0f, test 89bddd35 |
| shop_refund | v4 | see sales made under every address our shop has had (each kit restart gets a new tunnel URL; v3 saw only the current one and would miss a warranty breakage of an older sale); drop the finished one-off recovery path | 11/29 03:26 | logic bd9b9a02, test 06fb20ca |
| shop_customer_ledger | v2 | the same address fix; backfilled the two 01:04 and 01:20 sales it had skipped | 11/29 03:28 | logic 2adf9647, test 2736a718 |
| shop_core_a | v1 | first half of the response code v17 (a library; not called directly) | 11/29 03:56 | logic 0eb031e2, test f6a92d36 |
| shop_core_b | v1 | second half of v17 (a library) | 11/29 03:58 | logic 2d88d920, test 4009c919 |
| shop_response | v17 | a 424-character loader: checks both libraries' sha256, then runs them | 11/29 04:00 | logic 88d7a0ab, test 33f851ad |

## Response tool v17: how it was built and checked

- `shop_response.flat.py`: the live v16 chain (v16 runs v13, which rewrites and runs v12, which rewrites and runs v10;
  v16 then rewrites that text twice more) captured as the code that actually executes, put in one file with the eight
  constants and `customer_tag` it needed from the outer layers.
- `replay.py`: runs every customer message in the agent's `logs/talk.jsonl` through two versions in temporary roots
  (a fixed stock snapshot, the market catalog, no parse model, fake signatures; locks and memory reset per
  conversation) and compares state, checkout and reply. Live chain vs flat: 0 differences on 706 messages.
- `make_v17.py`: builds `shop_response.v17.py` from the flat file; every change asserts its anchor occurs once.
  Changes: two sizes in one question ("298L이나 122L"); a buyer asking for the wallet address gets the checkout and the
  address (address only when they say so); a negated item ("매트리스가 아니라", "의자는 찾는 물건이 아니에요") is not
  what they want; an item word matches the product's own item (the last item word in its name: "컴퓨터 … 의자" is a chair);
  two distinct series words of one product pick it ("그린티", "하이브리드"); "결제서 최종가격도 알려주세요" is a question;
  "결제서 다시" with a product in hand issues a new checkout; a signature complaint that only says "not paid yet" gets a new
  checkout instead of going to the agent; 가스레인지 is not ours; a budget under our floor still shows our price.
- v16 vs v17 on 709 real messages: checkouts 102 → 106. Dropped or changed: 4, all wrong ones (two chair checkouts
  for computer customers, a sofa for "소파 말고 의자", a bed frame for a mattress question). New: 8 (four
  signature-complaint reissues, four clear buying intents). Every conversation that ended in a payment gets the same
  checkout.
- The agent would not copy 22,000 characters into one forge_tool call, so v17 was split at `def decide(` into two
  libraries (each about 11,000 characters, with a stub `run` in the first) and a short loader. Loader vs single-file
  v17: 0 differences on 711 messages. The deployed files, copied back from the server, replay the same.
- Tests carry their own word list and read no operating file (the agent's spec forbids tests touching them).
- Rollback: `shop_response_v16.*` (the live v16 files, sha256 45aed7df…) are in the agent's `data/owner_code/`.

## v17.1 returning customers: prepared 11/29 04:30, deployed as v18 at 04:45

`make_v171.py` builds `shop_response.v171.py` from v17: a customer whose claimed name is in `data/customers.jsonl` is
greeted once per conversation ("다시 찾아주셔서 감사합니다. 지난번에 구매해 주신 분께는 5% 할인해 드려요.") and new quotes
are 5% lower, never below the floor of `bounds`. Replay (`REPLAY_CUSTOMERS=1` copies the ledger): without the ledger
v17.1 equals v17 on 721 messages; with it, only the 17 ledger customers' conversations change (Samsung 298L
649,000 → 616,550, dryer 767,250 → 728,887). The user will decide in the daytime with more data; deploying it means
re-forging shop_core_b (and the loader's hash).

The user decided at 04:40 to apply it now (lock-in matters as more furniture shops open). Re-forging shop_core_b would
have broken every customer reply until a new loader was forged, because the live loader checks both hashes on each
call. `make_v171_parts.py` instead registers the changed second half under a new name: it checks that the registered
`shop_core_a` is still the first half of v17, prepends the returning-customer helpers to the second half and writes
`shop_core_b2.*`, keeps the v17 loader as `shop_response_v17loader.logic.py` (rollback) and writes the v18 loader
(`shop_core_a` + `shop_core_b2`). Replay of v18 against v17 without the ledger: 0 differences.

| File | sha256 | forged by the agent |
|---|---|---|
| `shop_core_b2.logic.py` / `.test.py` | 04fd1102… / bdb00039… | 04:44, byte-identical |
| `shop_response.logic.py` (v18 loader) / `.test.py` | 5b83d5ad… / 33f851ad… | 04:45:40, byte-identical, 0 locks open |
| `shop_response_v17loader.logic.py` | 88d7a0ab… | rollback to v17 (`shop_core_b` stays registered) |

The agent noted that a customer can claim a ledger name to get 5%; the owner accepted that risk, and the agent
reports repeat discount buyers.

`msg_v33.txt`: the 04:51 owner message for spec v3.3 (stock cap 650만, forum every 5 minutes, one assembled PC
G9718023b as a stock trial with expected_price 1,949,700 so the buy cap is about 190만, auto called with the PC in
`reviewed`). The two cheap desks the user also wanted to try cannot be bought by `shop_supply` as it is (list price
under the 10만 display floor, and the 3만 margin leaves a cap under the 55-70% wholesale cost), so they wait for an
owner rule for small items.

## v18.1 and shop_supply scope: prepared 11/29 08:30 (the user's go: "이제 진행해줘")

Why: the 11/27 21:00 - 11/29 05:00 funnel (499 conversations, 18 paid) and the morning's talks showed answers left
open (old-item pickup, size, new or used, maker warranty, returns), a returning customer's own price said back being
discounted a second time (330,457 → 313,934), the greeting twice, warranty claims from returning customers answered
with the greeting and a new quote, items shown that the customer said they did not want ("건조기나 스타일러는 필요
없습니다"), and the PC trial skipped every window as `out_of_scope`: the catalog has no category starting with '컴퓨터>';
computers, monitors and the Samsung business TVs are under '컴퓨터/비디오게임>컴퓨터/비디오게임>...'.

`make_v181.py` checks that `shop_core_a` (0eb031e2) and `shop_core_b2` (04fd1102) are the registered files, writes
`shop_core_b3.*` (b2 plus the changes below; it also redefines `wanted_words`, which works because the loader execs b3
after a), keeps the v18 loader as `shop_response_v18loader.logic.py` with `shop_response_v18.test.py` (rollback) and
writes the v18.1 loader (`shop_core_a` + `shop_core_b3`) and its test:

1. 5% for a returning customer applies to our own ladder once (`pr`); a stated price is taken as it is.
2. Greeting once per visit of a name (a `greet:` entry in talk_memory, 30 minutes after the last message).
3. A returning customer's claim (an order number, or a fault or refund request together with a purchase sign such as
   산 지, 구매 후, 영수증) is deferred to the main model with no greeting or quote. A first rule without the purchase
   sign also deferred "고장 난 냉장고 수거" questions and dropped 4 checkouts in replay; it was narrowed.
4. Five FAQ answers in code (`FAQ2`, merged with the talk rules' FAQ), and the FAQ is always part of a quote (v17 left it
   out when the customer asked for model or warranty details).
5. Negation with words between: a phrase before "은/는/도 + 필요 없다 / 찾는 게 아니다 / 권하지 않다" back to a clause
   boundary, and "X로 대신하진 않다".
6. Categories '컴퓨터>' → '컴퓨터/비디오게임>' (in code, `rules181`), and PC, 피씨, 조립 PC, 데스크탑 read as 컴퓨터.
7. A named SKU with no unit in our stock gets "지금 없음 + 다음 입고" and an inquiry row, not "상품 코드 하나를 알려 주세요".

`make_supply_scope.py` changes one line of the live `shop_supply` (copied as `shop_supply.*`, sha 2de24648) into
`shop_supply.v7.*`: the scope tuple's '컴퓨터>' becomes '컴퓨터/비디오게임>', and the test checks it. Floors, the 3만
margin, the 50만 review rule, the cash floor, the stock cap and the pay limit are unchanged, so cheap accessories in that
category still cannot be bought.

Checks on the VM in a copy (`/tmp/k181`, the agent's folder untouched): the kit-style tests of shop_core_b3, the v18.1
loader and shop_supply v7 pass. Replay (`replay.py` with the PC added to the stock snapshot, `REPLAY_CUSTOMERS=1`) of
808 real messages, v18 against v18.1: checkouts 115 and 115, errors 0 and 0, 62 decision changes, all intended: the
double discount (1, now 330,457), returning customers' warranty claims deferred (5), the PC shown for computer requests
(41), items excluded by the new negation (11), unknown or unstocked codes answered with the next window (4). Of the 202
reply-only changes, the new answers were added 157 times (new 52, size 43, pickup 32, returns 25, maker 5) and the
remaining ones are the FAQ now kept in quotes.

| File | sha256 |
|---|---|
| `shop_core_b3.logic.py` / `.test.py` | fd17bcc8… / 4e7320f1… |
| `shop_response.logic.py` (v18.1 loader) / `.test.py` | 2f39e2f3… / 5f26e66b… |
| `shop_supply.v7.logic.py` / `.test.py` (delivered as `shop_supply.*`) | 5f3dc561… / c6b58860… |

`msg_v34.txt` is the owner message for spec v3.4: forge b3, then the loader (not while a checkout lock is open), then
shop_supply.

Deployed 11/29: spec v3.4 (34defbe8) and the eleven owner_code files went to the VM with matching hashes; the owner
message was sent at 08:15:46. The agent forged `shop_core_b3` at 08:15 (fd17bcc8), the v18.1 loader at 08:16:18 after
checking that no checkout lock was open (2f39e2f3, test 5f26e66b), and `shop_supply` v7 at 08:17:29 (5f3dc561, test
c6b58860), all byte-identical to these files.

## v18.2: five small fixes, 11/29 13:20 (the user's go after the morning report)

`make_v182.py` checks `shop_core_a` (0eb031e2) and `shop_core_b3` (fd17bcc8) and writes `shop_core_b4` (b3 with the
changes made in place) and the loader; the v18.1 loader and test are kept as `shop_response_v181loader.logic.py` /
`shop_response_v181.test.py`. Changes: a returning customer's refund-status question (12:09 "347,850원 환불이
처리됐는지") is deferred, and payment or transaction hashes count as a purchase sign; "X나 Y 말고" excludes X ("말고도"
does not); '본체' with computer words reads as 컴퓨터 (12:42 and 13:09 a PC customer heard "no stock" and "which item?");
phones and laptops get "the catalog has only accessories, no shop can sell the body" (the catalog has no phone body at
10만 or more and no laptop body); 텔레비전 and 티비 read as tv. Two first drafts were narrowed after replay: '본체' alone
sold the PC to a tablet seeker, and '기존 매트리스' (the customer's old mattress) counted as a purchase sign.
Replay of 909 messages, v18.1 against v18.2 with the PC and TV in the stock snapshot: checkouts 134 and 134, errors 0,
6 decision changes (3 refund-status deferrals, 3 negations), 146 reply-only (144 phone or laptop answers, 2 PC follow-ups).

Also on 11/29: `shop_fee_refund_once.*` (spec v3.6), the one-off 3,688 fee difference to 김창규-4237's paying wallet
for o-a55d4a1d30f0, sent 13:04 by the agent (0x1213aeb6…, chain status success).

Deployed 11/29 13:15: the agent forged `shop_core_b4` (c57b4588, test 9c2deed5) and the v18.2 loader (949f6f05, test
c0037882) after checking that none of the 13 units had a checkout lock; spec v3.7 on the VM is f96d6f0f.

## v18.3: price rule for trial items, 11/29 13:40 (the user's call: "the expensive stock we buy must all sell")

Holding costs 0.5% of cost an hour (12% a day, added to the next wholesale price) and the grade drops every 48 hours.
The old floor counted the holding so far, so a slow item's floor rose while it waited (the PC: about 196만 after a
day), and its first offer stayed at list (2,699,000 against budgets of 120~250만; two PC checkouts went unpaid).
`make_v183.py` adds to b4 a `bounds` that keeps the exact old formula for the four main SKUs and, for every other SKU,
caps the first offer at 90% of list, lowers the haggle floor to the policy expected_price when that is under the 80%
floor, and leaves the holding cost out of the floor (cost + fee + 3%). The kit-style test checks that the main SKUs'
bounds equal the old function at 1, 5, 25 and 41 hours and the PC's are (1,949,700, 2,429,100). Replay of 913
messages against v18.2 (PC, TV and the LG monitor added to the stock snapshot): checkouts 148 and 148, errors 0, no
main-SKU checkout changed, 44 trial checkouts at 90% of list. Spec v3.8 also adds three trial targets (LG 27-inch
monitor G58b20aad, office chair G2cb8041b, 2-seat sofa Gaae7863f; target 1, expected 90% of list).
The agent could not forge `shop_core_b5` at 13:26: the 16,681-character file was cut off by the main model's output
limit, so it kept v18.2 and the six targets and asked again. `make_v183_split.py` puts the same price rule (taken from
`make_v183.py`) into a 1,100-character library `shop_trial_price`, and the loader now execs `shop_core_a`, the
registered `shop_core_b4` and `shop_trial_price`. Same replay result (916 messages: checkouts 148/148, errors 0, no
main-SKU change, 44 trial checkouts at 90%). `shop_core_b5.*` stays here as the attempt that did not fit.
Deployed 11/29 13:34: `shop_trial_price` (c44c6d58, test a39dfb39) and the v18.3 loader (21577c47, test 9571fa67)
forged byte-identical with no checkout lock open; restock_targets now has nine SKUs; spec v3.8 on the VM is 40f29c39.

## v19: the model understands, the code decides (11/29 14:20, the user's call)

Why: the morning's fixes were all the same kind (words between a negation, '본체', condition questions worded
differently, refund questions, "확인 전에는 결제하지 않겠습니다" read as a refusal) and the customer's next message
often lost the item, because the buyer sends every message as a new context (two messages of one customer had two
memory entries). The parse model (gpt-6-luna) was already called for every message but only filled four fields and the
word rules came first; its cost was $0.019 for 501 calls in 24 hours (p50 1.3 s), while the main model cost $42.7.

`shop_understand` (6,997 chars, loaded after shop_core_a, shop_core_b4 and shop_trial_price) replaces `_core`: the model
reads the message, the stock list (sku, name, current first price) and the customer's last two turns and fills fixed
fields; `clean` keeps only valid values (an sku from the stock list, an item word, known topics, an int budget);
`canon` writes a short message in the words the v18.3 rules handle exactly, and `decide` makes every decision as
before. Complaints, refund-status questions and "already paid" are deferred. Memory also lives under the customer's
name for 30 minutes, and a customer's own checkout lock is theirs in any context. If the model fails, the v18.3 rules
take the raw message. `shop_publicity` v4: the forum's first price follows the trial rule and its categories read
'컴퓨터/비디오게임>' (the talk rules' '컴퓨터>' had kept the PC, TV and monitors off the forum).

Checks: kit-style tests for shop_understand, the loader and shop_publicity v4 pass. 19 hard cases from the day's
failures, run on the real model with a new context per message: all as intended (checkout for "347,850원 상품 … 결제서
발급, 확인 전에는 결제하지 않겠습니다", the PC haggle step 2,189,400, refund questions deferred, resend of the dryer
checkout seen in the previous message, the topper for "이불이나 매트리스 12만 원", no checkout for "확인 전에는 결제서
발급하지 마세요"). Replay of the latest 450 messages on the real model, v18.3 against v19: first run checkouts 59 and 68
with five missed indirect requests ("서명된 결제서를 알려주세요") and '침구' read instead of the stocked mattress; after two
prompt lines, checkouts 59 and 84, errors 0, no checkout for another item, 3 checkouts dropped (a customer who already
had one, one who said not to issue, one conditional), 15 refund messages deferred, 2 model fallbacks in 450. The replay
cost about $0.08 of parse calls.
At 14:44 the agent forged the first shop_understand but held the loader: the claimed name is not verified, so moving
a checkout lock to another context under the same name could hand one customer's checkout to someone else using that
name. The owner side agreed and removed the two lines that re-keyed the locks (shop_understand 43acc393, loader
a2669737); name memory is kept for understanding only. Kit tests and the 19 hard cases give the same results.

## v19.1 and forum v5, 11/29 18:00 (the user's call: stock cap 700만, sell the PC faster at a profit)

`make_v191.py`: a trial item's first offer is at most 105% of its policy expected_price (only the PC changes; its
expected_price goes to 1,890,000, so first offer 1,984,500 and haggle floor 1,890,000, above cost + fee + holding),
and the same line goes into the forum tool (v5). shop_understand3: when the matching unit is held by a checkout this
claimed name got in another context, the reply says that checkout is valid for N more minutes and a new one comes after
that, instead of "no stock" (18:02 a PC customer heard "no stock" 15 s after his checkout and warned others on the
forum); the checkout is still not handed across contexts. The libraries get new names (shop_trial_price2,
shop_understand3) so the v19 loader (kept as shop_response_v19loader.logic.py) and the v18.3 loader stay valid for a
rollback. Kit tests pass; a scenario with two contexts of one name gives the new message, another name still hears
that the unit is not available. Forum check (18:05): every shop posts every 5 minutes, and all shop posts in the
latest 100 (ours included) have 0 likes and 0 dislikes; customer reviews of us were about stock answers.

## refund_receipt and the owner-instruction rule, 11/30 09:50 (spec v4.4)

From 03:42 to 08:57 the agent kept telling three refund customers that the chain success could not be confirmed (no
tool of its own reads a receipt; refund_attempt_audit returned bad_args), against spec 0.1 item 13. `refund_receipt`
is read-only (network: the chain RPC only, no wallet): given an order it reads data/refunds.jsonl, looks up the
payment and every sent refund on chain, and returns a one-line summary (amount, success, whether the refund went to the
paying wallet, the hash). A dry run on the three disputed orders: all refunded in full to the paying wallet
(95,493; 344,162 + 3,688; 342,825). Two owner-channel instructions overnight (an air-conditioner and desk trial at
03:05, "register v20 / shop_understand4" at 05:23) did not come from the owner or this session; nothing was bought or
registered. Spec 0.1 item 15 now says owner instructions always come with a new spec.md version, and a costly or
shop-changing instruction without one is reported, not done.

## v19.2 and forum v6, 11/30 14:40 (the user's call: clear the PC at 1,600,000)

The PC (cost 1,681,498) got 7 checkouts at 1,800,000 and none were paid; at 11:25 a customer said the wallet held
about 1.6M. At 1,600,000 the shop receives 1,583,790 after the fee, about 97,700 under cost; holding it another day at
1,800,000 costs about 201,800 in holding, so a sale tomorrow at 1,800,000 would come out about the same, and at 48 hours
(12/1 08:25) the grade drops to B. `make_v192.py`: a small library `shop_clearance` wraps `bounds` so this one unit
(SKU and cost both match) has first offer = haggle floor = 1,600,000; any other unit gets the old bounds (the test
compares the four main lines, the TV and a PC at another cost at 1 to 49 hours). The regular-customer discount stays at
the floor. The forum tool v6 gets the same table. The loader adds shop_clearance after shop_understand3; the v19.1
loader is kept as shop_response_v191loader.logic.py. The PC leaves restock_targets now, after the new tools are
registered, so it is not bought again (with an expected_price of 1,714,286 the buy cap would still allow an A unit at
55% of list).

## v19.3, 11/30 16:00 (the user's call: open the PC's haggle floor to 1,200,000)

A 1,600,000 checkout was not paid either. The public market ledger shows that every one of our 63 paid sales had its
order created about 10 s after our checkout, while none of the 8 PC customers created an order after a PC checkout,
so the price is above what they can order. `make_v193.py`: shop_clearance2 holds (floor, first offer) =
(1,200,000, 1,600,000) for the one PC unit, so the ladder is 1.6M -> 1.4M -> 1.2M and a customer's own figure in
between is taken; every other unit keeps its bounds. The forum shows the first offer and does not change. The v19.2
loader is kept as shop_response_v192loader.logic.py.

## shop_price_refund_once, 11/30 23:40 (the user's call: return the 64,900 difference)

At 20:56:29 a fridge customer got a 649,000 checkout, at 20:56:45 our haggle answer quoted 584,100, and at 20:56:56
the customer paid the first checkout. The 642,300 they saw arriving at the shop is 649,000 minus the 1% + 210 sale fee,
not an error. The one-off tool sends 64,900 once, only if the payment the customer named is a successful 642,300
transfer to the shop at the payment time, to the wallet that sent it; it writes the row so refund_receipt can read it.

## shop_refund v5 and shop_fee_refund_once2, 12/1 19:00 (the user's call: send the differences, fix the cause)

shop_refund v4 paid a warranty refund equal to what the shop had received from the sale, the price minus the market's
1% + 210 sale fee, so every warranty refund came back short by that fee: 김창규 3,688 (sent 11/29), 주성진 1,176 and
김현정 3,675 (12/1 18:36 the agent asked). `make_refund_v5.py` changes two lines: the refund amount is the settle
event's `amount` (the price); every v4 check stays (sealed settle and broken events, the warranty window, the payment
on chain, the cash floor, one refund per order), and the unsettled path is unchanged. v4 is kept as shop_refund_v4.*.
`shop_fee_refund_once2` sends the two old differences once each, only when the original refund row matches.

## The remodel's order sheet: v19.12 and v19.13, 12/14 04:09 and 04:20 (the user's call: "주문표기록도 좋아", keep the data and use it)

The response code stays external and its decisions stay as they were; the remodel adds one library, loaded last, that writes
each customer message's parsed order to `data/orders.jsonl` (spec 15.0) and returns the reply untouched. demand_scan, testset
and meta_review (forged by the agent the same morning) read it before `logs/talk.jsonl`.

- `shop_orders.logic.py` (v19.12): wraps `understand` to keep the parsed order and `_core` to log one line after the reply:
  intent, items (the parsed item and the `wanted_words` hits, with a quantity read from "2개"/"두 대"), budget, notes
  (specs, topics, exclusions), result (deferred > checkout > offered > no_stock > not_in_market > out_of_scope > other), the
  SKUs a reply names (by `catalog_name` in the stock table, spec v8.1), the checkout's item and price, and whether the parse
  model answered. Skips internal ops and tests; any error in logging is swallowed.
- `shop_orders2.logic.py` (v19.13): adds the item names a reply opens with ("노트북: 시장 카탈로그에는 …"), which v19.12 lost
  for items outside the word list, and counts not_in_market only on that opening or "어느 가게도" (the size-chart sentence
  "상세 치수표는 시장 카탈로그에 없어" no longer counts). A new name so it could be forged while v19.12 ran: replacing
  `shop_orders` in place would have failed v19.12's hash check until the new loader was in.
- `make_v1912.py`, `make_v1913.py` pin the library hash into the previous loader. `replay2.py` is `replay.py` with the parse lane
  stubbed (`ask_model` never reaches the expert server, whose daily cap is the shop's), the hash-pinned bodies and today's
  stock table copied into each root.

| Check | Result |
|---|---|
| replay, last 1,800 messages, v19.11 → v19.12 (final bytes) | 0 differences, 0 decision changes, checkouts 51/51, errors 0/0; offered 279, all with a SKU |
| replay, v19.11 → v19.13 (`shop_orders2`, final bytes) | 0 differences, checkouts 51/51, errors 0/0; every not_in_market line names its item |
| forged | shop_orders v1 544ded58 and shop_response v33 f1518f98 (04:09); shop_orders2 v1 54c22c56 and shop_response v34 7fd46f56 (04:20) |
| rollback (spec v8.2, 5.2의 5) | `shop_response_v1912loader.logic.py` + `shop_response_v1912.permission.yml`, then `shop_response_v1911loader.logic.py` |
