def test(run,kit):
 import types
 d={'name':'집밥장인 가마솥 순살갈비탕 블랙','size':'700g X 1팩','sku':'G1','grade':'B','cost':1000}
 assert run.__globals__['_norm']('700g×1팩')==run.__globals__['_norm']('700g X 1팩')
 assert run.__globals__['_query_matches'](d,{'query':'갈비탕','size':'700g×1팩'},run.__globals__['datetime'].now(run.__globals__['timezone'].utc))[0]
 pork={'name':'도드람한돈 생삼겹살','size':'500g','sku':'G2','grade':'A','cost':1000}
 now=run.__globals__['datetime'].now(run.__globals__['timezone'].utc)
 assert run.__globals__['_query_matches'](pork,{'query':'도드람한돈 생삼겹살 두툼한 구이용'},now)[0]
 return {'ok':True}
