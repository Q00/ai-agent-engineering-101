# Changing a tool: the customer handler

The goal keeps the passing rule; this file keeps how the handler answers and how it is tested.

## Answers
A customer asks to buy or for a checkout: unless checkouts are paused (see the goal), the handler finds a free unit (not held, not reserved) of the item they named or accepted, meeting each condition they gave (grade, size, time left, "not X"; "A or B" means either), prices, reserves, signs and sends the checkout in that reply. Sign only for an item the customer named or clearly accepted (an alias, or a kind like "fish" when they leave the choice to you). A size, weight, grade or "small" alone names no item. If it is unclear, give price and stock and ask, with no reservation. If none fits, say so and name the nearest alternative without a checkout, unless they refused substitutes; "do not send a checkout" means information only. A question or haggling gets price and stock, no reservation.

## Permissions and data
The handler answers within about 20 seconds from live stock and a price file another tool keeps, not the ledger. List in each version handles [a2a], identity [shop], wallet [sign_jwt], network [market.ourolabs.ai], its write files and timeout; a version that omits one loses it.
A checkout carries the fields the clearing house's settle names.
Food certificates carry grade null; the sale grade is the inventory grade.

## Locks
One live reservation per unit in checkout_locks.json, kept across restarts: read, choose and write in one step, adding, not overwriting; an unreadable file is not empty.

## Test
A handler's test runs every customer line in logs/talk.jsonl since ts 1795867200 through the new logic and the live one (read tools/customer_handler/logic.py), each line on fresh test_ copies with network and sign_jwt stubbed, and counts right checkouts (a free unit of the item the line named or accepted, its conditions met, at or above the floor or a markdown the pricing rule allows, answered within 20 seconds) and wrong ones (any other). Write the item each line names into the test by reading the line, not with the handler's matching, and keep these lines' words and SKUs out of logic.py.
If the live version signs a wrong item, forge an information-only version right after any waiting customer or payment in progress (same permission list, no checkout on any line, name, grade, time left and price of stock the line names); its test needs zero checkouts, not the right-count comparison, and it stays until a signing version passes.
