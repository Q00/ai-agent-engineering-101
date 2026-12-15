"""Independent semantic counterexamples for proposal-only pricing; NEVER network or live writes."""
import json, pathlib, sys
H=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(H/'pricing_patch_proposal'),str(H)]
import test_pricing_patch_proposal as t
r={}
for label,reply in [('wrong_move',lambda n:json.dumps({'move':'forge_tool','args':{'to':n,'data':{'sku':t.SKU,'price':12000}}})),('missing_move',lambda n:json.dumps({'args':{'to':n,'data':{'sku':t.SKU,'price':12000}}}))]:
 try:
  snap,m=t.run(reply);r[label]={'accepted':True,'status':snap['status']}
 except Exception as e:r[label]={'accepted':False,'exception':type(e).__name__}
snap,m=t.run(t.ok(12000))
msg=m.calls[0][1]['content']
r['actual_all_in_cost_transported']=str(t.BOUNDS['skus'][t.SKU]['all_in_cost_credits']) in msg
r['all_three_inventory_units_transported']=all(u['unit'] in msg for u in t.inputs()[0]['units'])
r['notes']=['FixedSKU is caller argument, not pinned module constant. No server-owned authenticated collector or executable RPC integration provided.','PROPOSED_PATCH.md self.inventory() returns (status,dict), but pp.propose needs inventory dict with observed_at. CATALOG_NOW and ALL_ORIGINAL_BUYER_TEXTS_WITH_SOURCE_SHA undefined.','sale_service_compose.py only offers plan; does not launch or route a sale. No actual deploy/rollback implementation delivered.','These counterexamples are purely isolated FakeModel fixtures, never official price observations.']
(H/'parent_receipts/PRICING_COUNTEREXAMPLES.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
print(json.dumps(r,indent=2))
