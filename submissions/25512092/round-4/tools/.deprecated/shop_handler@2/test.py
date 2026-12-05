def test(run,kit):
 r=run({'text':'대량 구매','data':{'qty':4}},kit); assert r.get('defer') is True
