def test(run,kit):
    from types import SimpleNamespace
    g=run.__globals__
    originals={k:g[k] for k in ("_read_holds","_load_policy")}
    orig=g["httpx"].get
    now=g["time"].time()
    sku="Gd0204ca5"
    units=[dict(sku=sku,unit="u-"+str(i),name="국산콩 연두부 300g×5팩",kind="food",grade="B",
                cost=cost,list_price=10000,expires_at=now+h*3600)
           for i,(cost,h) in enumerate(((5230,90),(4800,96),(20000,0.6)))]
    try:
        g["_read_holds"]=lambda now:{}
        g["_load_policy"]=lambda:{}
        g["httpx"].get=lambda *a,**k:SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"units":units})
        out=run({"sku":"연두부"},kit)
        assert out["ok"] and out["count"]==2,out
        expected=g["_compute_price"](units[0],now,{})[0]
        assert {x["selling_price"] for x in out["units"]}=={expected},out
        assert all(not {"cost","list_price"} & x.keys() for x in out["units"]),out
        print("tofu same-grade fixture single price:",expected)
        assert run({"sku":"Gd0204ca5"},kit)==out
        assert run({},kit)=={"ok":False,"error":"sku_required"}
        g["_read_holds"]=lambda now:{"u-0":{"until":now+100}}
        out=run({"sku":"Gd0204ca5"},kit)
        assert out["count"]==1 and out["units"][0]["selling_price"]==g["_compute_price"](units[1],now,{})[0],out
    finally:
        g["httpx"].get=orig
        g.update(originals)
