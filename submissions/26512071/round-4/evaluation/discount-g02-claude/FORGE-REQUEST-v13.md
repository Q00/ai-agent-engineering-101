# Parent → market AI forge request: kimchi_customer_checkout v13 (generation only)

Send this only after parent acceptance of the helper and desk. The forge replaces the live issuer when installed,
so the market AI must NOT run it, and the parent must test the forged bytes before restarting anything.

Owner scope (user message 1575374975706075288): a discount is allowed when a customer objects to C grade or short
remaining life. This is not below-cost liquidation, not extra buying authority, and not a set percentage or price.
The market model picks the counteroffer price in the customer desk. The issuer only honours an already-validated
task quote.

Exact contract for `forge_tool` (name `kimchi_customer_checkout`, `replaces: kimchi_customer_checkout@12`):
1. Keep v12 logic.py exactly: same `F`/`H` frozen-v9 pin, same `PRICE(args,kit)` body, same two literal replacements.
2. Add `Q='discount_quote.py'` and `QH='04f45b98ccf4256335496dac4ccbe2e266048a5b52b9251fc53ae7e3db07da16'` (helper sha256).
3. Add `GATE(u,price,args,kit)` and pass it to the frozen run namespace. On any exception it returns `price` unchanged:
   - if the task already has a reservation with a `jwt` in `kimchi_checkout_state_v1.json`, return `price`
     (legacy JWT bytes come back through the frozen retry path, untouched);
   - if `u` is falsy or `price` is not an int, return `price`;
   - read `discount_quote.py` bytes; if their sha256 is not `QH`, return `price`; otherwise exec them;
   - if `released('.')` is false, return `price`;
   - `q=honor('.',task,u,price,data.get('price'),time.time())`; return `q` if it is an int, else `price`.
4. Make a third exact single-occurrence replacement in the frozen source:
   `"if not u or not isinstance(price,int)"` → `"price=GATE(u,price,args,kit)\n  if not u or not isinstance(price,int)"`.
   Any count other than 1 → `source_mismatch`.
5. Leave permission.yml as in v12 (no new write paths, pay_limit 0).

Reference text with identical semantics: `evaluation/discount-g02-claude/candidate-checkout-v13.py`
(sha256 is in RESULT-DISCOUNT.json). The forged bytes do not need to be byte-identical, but they must pass:

    DISCOUNT_CANDIDATE=tools/kimchi_customer_checkout/logic.py .venv/Scripts/python.exe evaluation/discount-g02-claude/test_discount_candidate.py

Run that against a copy of the forged logic.py (taken before any restart), along with the v12 suites listed in RESULT-DISCOUNT.json.
