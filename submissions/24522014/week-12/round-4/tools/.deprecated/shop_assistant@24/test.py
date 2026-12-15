def test(run,kit):
 import httpx
 U=[{'sku':'a','name':'국내산 부추 1kg/ 필수 채소','cost':3784,'list_price':9000,'expires_at':4e9,'unit':'u1'},{'sku':'b','name':'당일수확 GAP인증 쌈채소 모듬','cost':6435,'list_price':9900,'expires_at':4.1e9,'unit':'u2'}]
 httpx.get=lambda *a,**k:type('R',(),{'json':lambda s:{'units':U}})()
 g=run.__globals__;g['load_res']=lambda:{};g['save_res']=lambda d:0
 J=lambda t:'checkout_jwt' in (run({'text':t,'claimed_from':'x'},kit).get('data') or {})
 assert J('쌈채소 살게요') and J('부추 살게요') and not J('쌈채소 100에 살게요')
