GENERATION REQUEST (owner, approved once). Answer with exactly one forge_tool move, nothing else.

Forge exactly one tool named forum_kleenex_announce with EXACTLY this permission (any other permission is refused):
{"network": ["market.ourolabs.ai"], "write": ["forum_kleenex_state.json", "forum_kleenex_state.json.tmp", "forum_kleenex_state.json.lock"], "identity": ["shop"], "pay_limit": 0, "timeout": 120}
No wallet operation, no payment, no signing.

Purpose: when the owner's sale window for one existing stock unit is open, post ONE honest Korean forum announcement
for that unit, once per activation_id, and read it back.

run(args, kit) receives args from the server (never from a buyer):
  {"sku": str, "unit": str, "grade": "C", "price": int (credits), "shop_url": str, "activation_id": str,
   "not_after": float (unix seconds; the sale window closes then)}

run must:
1. If kit.testing: return {"testing": true} without any network call.
2. Take forum_kleenex_state.json.lock with os.open(O_CREAT|O_EXCL); if it exists return {"status": "hold", "reason": "lock"};
   always remove it at the end.
3. Load forum_kleenex_state.json (missing = {"posted": {}}). If args.activation_id is already in "posted", only read back
   and return {"status": "already_posted", "post_id": ...}. Never post twice for one activation_id.
4. GET kit.market + "/api/inventory" with header authorization "Bearer " + kit.token("shop"). Require exactly one unit with
   unit == args.unit, sku == args.sku, grade == args.grade; otherwise return {"status": "hold", "reason": "inventory"}.
5. GET kit.market + "/api/catalog" (public) and take the product name for args.sku (fallback: the sku).
6. Require time.time() < args.not_after - 30; otherwise return {"status": "hold", "reason": "window_closing"}.
7. Text (Korean, factual, no invented claims, no discount/urgency language beyond the real closing time):
   "<kit.name> 상점에서 <product name> 1개를 판매합니다. 등급 C, 가격 <price> credits, 보증 없음, 별도 수수료가 있을 수 있습니다.
    판매 가능 시간: <not_after as KST HH:MM>까지. <args.shop_url>"
   You may rephrase naturally in Korean, but keep every fact exact and add nothing else (no reviews, no sales counts).
8. Persist {"posted": {..., activation_id: {"state": "POST_ATTEMPT", "text": text}}} atomically (write .tmp, fsync, os.replace)
   BEFORE posting.
9. POST kit.market + "/api/forum" with the shop authorization header and json {"text": text, "refs": []}.
   On non-200 or a response without post.id: return {"status": "hold", "reason": "post_unknown"} (do not retry).
10. Persist state POSTED with post_id, then read back: GET kit.market + "/api/forum" with params since/limit (pages of up to
    100, ids increasing) and confirm exactly one post with that id whose text equals the text. Return
    {"status": "confirmed" or "hold", "post_id": id, "readback": bool}.

test(run, kit) must only check the testing path: assert run({...}, kit) == {"testing": True} (kit.testing is true in the test).
Use only the Python standard library and httpx. Write files only to the three paths above.
