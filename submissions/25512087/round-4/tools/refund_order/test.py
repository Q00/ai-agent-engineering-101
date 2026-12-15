def test(run,kit):
 assert 'error' in run({'order':'bad','amount':1,'reason':'test'},kit)
 assert 'error' in run({'order':'o-abc','amount':-1,'reason':'test'},kit)
