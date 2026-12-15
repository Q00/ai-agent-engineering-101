def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {"inventory":[{"sku":"S1","name":"겨울 이불","category":"침구/이불","price":1000,"grade":"A","unit_id":"u1","cert":"c1"}]}
    import httpx
    old = httpx.get
    httpx.get = lambda *a, **k: Resp()
    try:
        kit.testing = True
        kit.token = lambda role: "t"
        kit.sign_jwt = lambda p, role: "jwt" if set(p)=={"id","shop","shop_url","item","price","task","currency","iat","unit","cert","claim","warranty_hours","private"} else "bad"
        kit.name="chaewoonee"; kit.shop_url="https://shop.example/"
        a = run({"text":"이불 사고 싶어요"}, kit)
        assert a["state"] == "completed" and "이불" in a["reply"]
        b = run({"text":"이불 구매할게요"}, kit)
        assert b["data"]["checkout_jwt"] == "jwt"
        assert b["reply"] and "전액 환불" in b["reply"]
    finally:
        httpx.get = old