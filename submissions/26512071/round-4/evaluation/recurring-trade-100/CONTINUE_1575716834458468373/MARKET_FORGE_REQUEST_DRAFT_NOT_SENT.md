# NOT SENT. Forge cap could not be guaranteed (see RESULT.json forge.blocker). Parent may send via a cap-enforcing path.

Official market AI only. Exactly ONE forge_tool action in this turn, name `demand_quote_guard_100`. Do NOT forge any
other tool, do NOT retry, do NOT auto-correct and re-forge after a failed test, do NOT run or call the tool, do NOT
call safe_restock_100. If the test fails, reply with the error and stop (a parent reproduces it before any correction).

Write logic.py as a copy of the current safe_restock_100 v8 logic.py (archive `tools/.deprecated/safe_restock_100@5/logic.py`,
EXPECTED `bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c`, the same OLD/NEW deadline strings,
normalization `raw.decode('utf-8').replace('\r\n','\n')` with REAL carriage-return/newline characters, never the
four-character literal backslash sequences) with only these additions:
1. HELPER='conditional_restock.py', HELPER_SHA='<parent-pinned sha256 of the accepted candidate helper>'; read its bytes,
   HOLD `helper_hash_mismatch` if the sha differs; exec those bytes in their own namespace and take `native_quote_gate`.
2. A=" if a.get('mandate_id')!=M or a.get('max_tokrw')!=100 or a.get('go') is not True:return fail('authorization')\n";
   HOLD `preintent_anchor_mismatch` unless the normalized source contains A exactly once.
3. Insert once, right after A: " w=_gate(sku,N,prior,er,u,total,qid,deadline)\n if w:return fail(w)\n" with
   `_gate` = native_quote_gate passed in the exec namespace. prior stays the native prior_settlement argument.
Everything else in the native path (cost/quantity/stock/signed-conflict/unknown/fees/pay/confirm/inventory) unchanged.
permission: network [market.ourolabs.ai], write [restock_records], identity [shop], wallet [pay], pay_limit 100000,
timeout 120. test.py: testing mode returns {'ok':True,'state':'TEST_ONLY','side_effects':[]} with no file/network/pay.
Oracle: tests/fixtures/seam_harness_logic.py.tmpl must behave identically under tests/test_quote_guard.py.
