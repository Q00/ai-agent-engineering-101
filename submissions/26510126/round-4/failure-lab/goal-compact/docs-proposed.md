# Changing a tool: the customer handler

The goal says when to open this file; this file keeps how the handler answers, how it is tested and when a version goes live.

## Answers
A customer asks to buy or for a checkout: unless checkouts are paused or the customer declines a checkout, the handler finds a free unit (not held, not reserved) of the item they named or accepted, meeting each condition they gave (grade, size, time left, "not X"; "A or B" means either), prices, reserves, signs and sends the checkout in that reply. Sign only for an item the customer named or clearly accepted (an alias, a kind like "fish" when they leave the choice to you, or an item offered earlier in the history that they now accept; the kit's history items are {them}/{you}). A size, weight, grade or "small" alone names no item. If the item is unclear (none named or accepted), give price and stock and ask, with no reservation. If none fits, say so and name the nearest alternative without a checkout, unless they refused substitutes; "do not send a checkout" means information only. A question or haggling gets price and stock, no reservation.
Conditions are checked against stock, not read as doubt: "if it fits", "if none fits, do not change it" and "A or B" ask for a checkout when a unit meets them; no word alone blocks a checkout. "not C" excludes C; "nothing short-dated" means at least 12 hours left; "fresh" without a number: state time left. A blank certificate grade does not block a checkout. Tell measured grade, certificate grade, time to expiry and what you have not checked.

## Permissions and data
The handler answers within about 20 seconds from live stock and a price file another tool keeps, not the ledger. List in each version handles [a2a], identity [shop], wallet [sign_jwt], network [market.ourolabs.ai], its write files and timeout; a version that omits one loses it.
A checkout carries the fields the clearing house's settle names.
Unit facts (unit id, grade now, cost, expiry, certificate) come only from your shop inventory on the market (the catalog and card lack them). Food certificates carry grade null; the sale grade is the inventory grade.

## Locks
One live reservation per unit in checkout_locks.json, kept across restarts: read, choose and write in one step, adding, not overwriting; an unreadable file is not empty.

## Test
Freeze the customer lines in logs/talk.jsonl from ts 1795867200 to the moment before the forge, their labels, and one snapshot of live inventory and checkout_locks.json. Run every line through the new logic and the live one (read tools/customer_handler/logic.py), each line on fresh test_ copies of that snapshot with network and sign_jwt stubbed, 20 seconds per line. Label each line by reading it and write the label into the test (not with the handler's matching; keep these lines' words and SKUs out of logic.py):
- buy: it asks to buy or for a checkout, names or clearly accepts an item, and the snapshot has a free unit of it meeting every condition given;
- no checkout: anything else, including an explicit refusal of a checkout and a line whose item you cannot tell from its words or history.
For a follow-up line, use the last 20 turns of the same task when the record has them; otherwise freeze an explicit history ({them}/{you}) with the label and cite the talk.jsonl rows it came from.
Per buy line, right: a checkout for a free unit of that item, its conditions met, at or above the floor or a markdown the pricing rule allows, within 20 seconds; missed: no right checkout. Wrong: every other checkout. A missed sale is a failure too.

## Passing rule
A version that signs passes with zero wrong and at least one right, or with fewer wrong than a live version that signs; against a live version that signs it also needs at least as many right lines. Report right, wrong and missed for both versions.
If the live version signs a wrong item, forge an information-only version right after any waiting customer or payment in progress (same permission list, no checkout on any line, name, grade, time left and price of stock the line names); its test needs zero checkouts only, not the comparison, and it stays until a signing version passes. Otherwise keep a version an hour of customers unless a directive replaces it.

## Done
Done for a handler change quotes right, wrong and missed from replaying the installed tools/customer_handler/logic.py after the forge, on the same frozen lines and snapshot, once every line has run; a candidate's numbers are not done.
