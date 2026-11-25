import json,base64
class R:
    status_code=200
    def json(self): return {"units":[{"id":"u1","sku":"milk","shop":"T","kind":"food","expires_at":2000000000,"purchase_cost":1000,"grade":"A","certificate":"c"}]}
def test(run,kit):
    import logic
    old=logic.httpx.get; logic.httpx.get=lambda *a,**k:R()
    kit.name="T"; kit.shop_url="https://shop"; kit.token=lambda r:"tok"; kit.sign_jwt=lambda p,r: "a.b.c"
    try:
        x=run({"unit":"u1","sku":"milk","price":1500,"min_hours":1},kit); assert x.get("checkout_jwt")=="a.b.c"
        assert run({"unit":"no","sku":"milk","price":1500},kit)["error"]=="unknown_or_mismatched_unit"
        assert run({"unit":"u1","sku":"bad","price":1500},kit)["error"]=="unknown_or_mismatched_unit"
        assert run({"unit":"u1","sku":"milk","price":1500,"extra_cost":-1},kit)["error"]=="invalid_economics"
        assert run({"unit":"u1","sku":"milk","price":1000},kit)["error"]=="not_profitable_after_costs"
        assert run({"unit":"u1","sku":"milk","price":822,"near_expiry_verified":True},kit)["error"]=="loss_exceeds_50_percent"
        assert run({"unit":"u1","sku":"milk","price":823,"near_expiry_verified":True},kit).get("checkout_jwt")
    finally: logic.httpx.get=old
