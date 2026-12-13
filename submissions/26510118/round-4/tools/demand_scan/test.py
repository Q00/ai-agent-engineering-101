def test(run,kit):
 import os,hashlib
 g=run.__globals__;build=g['build'];classify=g['classify']
 cat=[{'sku':'G00000001','name':'매트리스','category':'가구>매트리스','list_price':100}, {'sku':'G00000002','name':'전기밥솥','category':'가전>밥솥','list_price':200}]
 talk=[{'ts':100,'text':'세탁기 있나요','reply':'카탈로그에 없습니다'}, {'ts':100,'text':'매트리스 주세요','reply':'결제서를 보내드립니다'}, {'ts':100,'text':'밥솥 있나요','reply':'판매 가능 재고는 없습니다'}]
 out=build(talk,[],False,{'items':[]},cat,100,24)
 assert out['buckets']=={'in_stock':1,'no_stock':1,'not_in_market':1,'other':0}
 items={x['word']:x for x in out['items']}
 assert items['세탁기']['not_in_market']==1 and items['매트리스']['in_stock']==1 and items['밥솥']['no_stock']==1
 assert items['밥솥']['catalog'][0]['sku']=='G00000002'
 orders=[{'at':100,'items':[{'word':'밥솥'}],'result':'checkout'}]
 out=build(talk,orders,True,{'items':[]},cat,100,24)
 assert out['messages']==1 and out['buckets']['in_stock']==1 and out['source']=='orders'
 path='data/tables/demand.json'
 def sha():return hashlib.sha256(open(path,'rb').read()).hexdigest() if os.path.exists(path) else None
 before=sha();r=run({'hours':24,'dry_run':True},kit);assert r['ok'] and r['dry_run'];assert sha()==before
