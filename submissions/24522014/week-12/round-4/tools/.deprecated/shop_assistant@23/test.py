def test(run,kit):
 import builtins as b,io,httpx as h,types as t
 o=b.open;b.open=lambda f,m='r',*a,**k:io.StringIO() if set('wa')&set(m) else o(f,m,*a,**k)
 U=[dict(sku='G1',name='생수 2L',cost=2387,list_price=5400,expires_at=9e9,grade='A',unit='u1'),dict(sku='G2',name='부추 한단',cost=3784,list_price=9000,expires_at=9e9,grade='B',unit='u2')]
 h.get=lambda *a,**k:t.SimpleNamespace(json=lambda:{'units':U})
 k=t.SimpleNamespace(market='m',name='n',shop_url='u',token=lambda r:'t',sign_jwt=lambda p,r:'jwt')
 R=lambda s:run({'text':s},k)
 try:
  x=R('생수랑 부추 값')['reply'];y=R('부추 얼마예요')['reply'];c=R('부추 살게요');d=R('부추 100에 살게요')
  assert '5850' in x and '5850' in y
  assert 'checkout_jwt' in c.get('data',{}) and 'checkout_jwt' not in d.get('data',{})
 finally:b.open=o
