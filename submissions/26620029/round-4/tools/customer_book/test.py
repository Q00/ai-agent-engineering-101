def test(run,kit):
 r=run({"action":"sync","rows":[],"shop_url":"https://example.test/shop/ddolcom"},kit)
 assert r["ok"]
 return "ok"