def test(run,kit):
 r=run({'price':6990},kit)
 assert r['ok'] and r['price']==6990
