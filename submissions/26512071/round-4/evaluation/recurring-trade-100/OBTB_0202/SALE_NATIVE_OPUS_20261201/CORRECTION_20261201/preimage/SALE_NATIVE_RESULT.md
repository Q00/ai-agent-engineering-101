# SALE_NATIVE_OPUS_20261201

**Production not deployed. No paid trade. Live signatures 0, payments 0.** This shows sandbox readiness only.

## Built
- `sale_native.py`: staged gate around the immutable native generic_sku_checkout route. It does real cert crypto verify against the market pubkey anchored on sealed-sale certs, enforces the explicitly released unit, consumes the real price_reader (TTL, cost floor, ceiling), requires strict args, and verifies the JWT after signing.
- `test_sale_native.py`: unchanged SDK Toolbox, Signer and forge_runner guard, ephemeral key, only the market HTTP mocked. 6/6 OK.

## Per unit
- **G0026722f u-668328692249 C**: cert_crypto=True grade_consistent=False reader_now=None proposal=None registry=None floor=None ceiling=None -> BLOCKED: no checkout_registry entry, cost bound, proposal price or permission.write path; signed cert grade A != inventory grade C
- **Ge7c7a1f6 u-dd53f4c44960 C**: cert_crypto=True grade_consistent=True reader_now=None proposal=9692 registry=9692 floor=9231 ceiling=20000 -> SANDBOX_READY; LIVE_BLOCKED (native price TTL expired at real clock; needs a fresh parent market-AI proposal)
- **Gfb75cab6 u-01bc1130a878 B**: cert_crypto=True grade_consistent=True reader_now=None proposal=7523 registry=9900 floor=7164 ceiling=9900 -> BLOCKED: proposal grade A != held grade B so reader rejects even at fresh clock; registry 9900 vs proposal 7523 (registry price is legacy, used only in reader staging mode); needs fresh proposal for the grade B unit

## Executed argv
- `.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_native.py readback --release Ge7c7a1f6:u-dd53f4c44960 --out evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/private/readback.json` exit 0 (RECEIPT_readback.txt)
- `.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/test_sale_native.py` exit 0 (RECEIPT_tests.txt)
- `.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_native.py start --release Ge7c7a1f6:u-dd53f4c44960 --task parent-sale-0001` exit 2 (RECEIPT_start_preflight.txt)
- `.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_native.py rollback` exit 0 (RECEIPT_rollback_check.txt)

## Negatives
- held_same_sku_outside_release: PASS, 0 signatures (release names another unit; and 2 same-SKU units where native would sign the first)
- arbitrary_jwt_on_allowed_tool: PASS, 0 signatures (JWT in args -> helper refuses; arbitrary bearer JWT straight into native Toolbox.call -> mock 401 -> native price_unavailable)
- expired_native_price_ttl: PASS, 0 signatures (helper price_ttl_expired; native through Toolbox at the real clock -> price_unavailable)

## Blockers
- fresh market-AI proposal required (adaptive_price_proposal.json TTL expired at 1795803591); producing it is a parent-only write
- Gfb75cab6: proposal grade A != held grade B
- G0026722f: no registry/cost bound/price/permission.write
- TOCTOU: native re-fetches inventory and signs the first unit of the SKU; pre-gate + post_verify refuse to deliver a mismatched JWT, but a signed journal reservation would remain (parent journal cleanup)
- public HOLD true / maintenance: nothing can sell live until the parent releases

## Parent integration (proposal only)
- 1. Parent runs the existing price snapshot producer to refresh adaptive_price_proposal.json (parent-only write)
- 2. Parent: .venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_native.py start --release Ge7c7a1f6:u-dd53f4c44960 --task <id>  -> gate must be pass
- 3. In the live runtime process (where Toolbox and ctx exist), route the sale through sale_native.native_sale(toolbox, ROOT, inventory_from_rpc, {"Ge7c7a1f6": "u-dd53f4c44960"}, args, shop_name, shop_address, time.time()) instead of a bare toolbox.call; deliver the JWT only on success
- 4. Rollback: nothing is installed; .venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_native.py rollback must print protected_changed []; remove the integration call to revert
