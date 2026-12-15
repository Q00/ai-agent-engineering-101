# Parent contract corrections — evidence before the next edit

## Live authoritative contracts (read, not setup instructions)
- https://market.ourolabs.ai/ROUND4.md
- https://market.ourolabs.ai/entities/wholesale/.well-known/agent-card.json
- https://market.ourolabs.ai/entities/clearing/.well-known/agent-card.json

The wholesale card explicitly documents per-unit cost and next-lot storage. The Round4 rules explicitly state storage is 0.5% of goods cost per hour; current authenticated inventory confirms storage_per_day=0.12.

## Correct current inventory facts are now available without exporting tokens
Parent found that our local inventory projection DROPPED the documented cost/storage fields. This was an adapter omission, not an absent backend contract. Parent TDD fixed decision_transport_launch.public_inventory, regenerated READONLY source approvals and restarted only the owned HOLD actor. New manifest404906e0763dbfd75d6b64be4545817ab96eb9cef532520abcff6242236d2bb9. Actual public card remains maintenance=true/products=[]; UNKNOWN13.994 unchanged.

Fixed localhost/app-key GET through batch_cli._rpc('GET','inventory') now returns cost/kind per unit and storage_due_with_next_lot, storage_per_day, storage_charged_every_seconds. Fresh evidence READONLY_INVENTORY_BRIDGE/PARENT_STORAGE_LIVE_VERIFIED.json. Observed due5296 is historical once this file is read; ALWAYS re-query. Actual goods costs3190+7742; food5860 is not a goods-storage base. Unit C is unchanged. Acq transfer+actual gas8757.175 is independently verified (COST_PROOF). Do not assume a missing due is zero or use stale5238.

## Do NOT invent buyer authentication unsupported by the protocol
The official rules explicitly say metadata.from is an UNVERIFIED CLAIM. The clearing card says checkout names no buyer order; the customer opens its own order after receiving checkout_jwt. Buyer identity is established by its signed checkout/payment mandates and actual chain sender at settlement, not by the public A2A sender string. Therefore do not promise caller authentication from claimed_from, but do not add a nonexistent buyer-auth prerequisite that blocks normal customers. Keep the signed offer bound to the actual server task, exact unit/SKU/C/price/shop URL and preserve it as an obligation. No fabricated buyer orders or source conditions.

## Price policy TTL is not proven JWT revocation
The live clearing card does not promise checkout exp enforcement. A read-only copy of UPSTREAM main server.py (scratch/round4_official_server_reference.py, sha29e5c8d2afd109b9e6471271ac9b10adc04c40e56575a190ee8d1c4ad37f8849) checks buyer-order expiry but jwt_payload merely verifies the signature; this is REFERENCE SOURCE, NOT proof of deployed bytes. Do NOT claim activation expiry or rollback invalidates already-issued JWTs. Journal every signed obligation durably and never auto-release it merely because phase TTL expires. Cost profitability can be evidenced at bounded, fresh issuance/handoff; do not claim an indefinite future settlement storage guarantee. If a required guarantee is genuinely unsupported, disclose it rather than fabricating a flag.

## Remaining real implementation work
The HTTP→Toolbox→original forge_runner→ephemeral HTTP Signer seam exists. Actual service start/bootstrap, parent source/authority provenance, a real native fresh-price provider, process-wide duplicate admission and final fresh handoff checks remain. The old CLI start only copied activation JSON. Reuse existing files and tests; do not rewrite the gate or repeat cost archaeology.

## Launcher correction
The previous native claude.exe got the exact model but its wrapper killed it after420 seconds, before30 turns/result receipt. A new author must use an adequate finite deadline (e.g.1500seconds), actual subprocess exit/final stream event accounting and no extra call/fallback. Do not conceal an unobserved cost/exit. Native exe path and SHA are in SERVICE_LAUNCH.json; CMD wrappers previously lost arguments.
