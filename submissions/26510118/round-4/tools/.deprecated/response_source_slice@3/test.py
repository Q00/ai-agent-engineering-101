def test(run,k):
 try:run({'part':'../logic'},k)
 except ValueError:pass
 else:assert False
 a=run({'part':'logic','packed':True},k);assert a['ok'] and len(a['sha256'])==64
 h=run({'op':'prepare_v11'},k);assert set(h)=={'logic','test'} and all(len(v)==64 for v in h.values())
