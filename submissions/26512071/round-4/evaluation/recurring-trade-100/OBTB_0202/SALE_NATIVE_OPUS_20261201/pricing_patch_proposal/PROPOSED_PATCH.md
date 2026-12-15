# Proposed pricing integration (NOT applied; pinned decision_transport_launch.py untouched)

Hosting point: a NEW parent-owned launch revision (not the pinned file), inside the same process as
`DecisionService` so the actor model never leaves the server:

```python
# in DecisionService (new revision), server-internal only - NOT exposed as a raw-prompt RPC
def price(self):                       # authenticated local RPC op 'price' (fixed SKU, no caller input)
    import pricing_patch_proposal as pp
    inv = self.inventory()             # existing server-owned real 3-unit read; must carry observed_at
    bound = price_reader._load(ROOT / 'adaptive_price_bounds.json')
    snap = pp.propose(self.model, self.kit, FIXED_SKU, inv, bound['skus'][FIXED_SKU], CATALOG_NOW,
                      ALL_ORIGINAL_BUYER_TEXTS_WITH_SOURCE_SHA, bound['seller_fee'], price_reader.floor_price, self.clock())
    _write_once(OWNED_DIR / f'price_proposal_{int(snap["generated_at"])}.json', snap)   # never adaptive_price_proposal.json
    return {'status': snap['status'], 'sku': FIXED_SKU, 'price': snap['prices'][FIXED_SKU]['price']}
```

Activation stays a separate parent step: the proposal is `status: proposed_not_active`; price_reader serves only
`accepted` proposals within `max_policy_age_seconds` (3600). No TTL extension; proposal9692 is never reused.

Parent next command (verification of this source before any integration):

```
C:\Users\qkrgk\Projects\agent-course-round4\submissions\26512071\round-4\.venv\Scripts\python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/pricing_patch_proposal/test_pricing_patch_proposal.py
```
