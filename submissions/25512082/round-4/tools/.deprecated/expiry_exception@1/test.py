from pathlib import Path
import copy

def test(run,kit):
 now=1796038200
 a={'unit':'u-da07b5d120c1','sku':'G17d416cc','grade':'C','price':9000,'budget':9000,'quantity':1,'confirmed':True}
 b={'unit':'u-f45dafccf102','sku':'G3b1047ec','grade':'C','price':13900,'budget':13900,'quantity':1,'confirmed':True}
 rows=[{'unit':a['unit'],'sku':a['sku'],'grade':'C','cert':'c1','expires_at':4102444800},{'unit':b['unit'],'sku':b['sku'],'grade':'C','cert':'c2','expires_at':4102444800}]
 def mock(): return {'inventory':{'units':copy.deepcopy(rows)},'offers':{},'archive':{},'now':now}
 old=kit.sign_jwt
 kit.sign_jwt=lambda payload,role:'mock.jwt.signature'
 try:
  for good in (a,b):
   m=mock(); out=run(dict(good,_mock=m),kit); assert out['checkout_jwt']=='mock.jwt.signature' and good['unit'] in m['offers']
  cases=[({'unit':'other'},None),({'sku':'wrong'},None),({'grade':'B'},None),({'price':8999},None),({'budget':8999},None),({'confirmed':False},None),({},'reserved'),({},'missing'),({'quantity':2},None),({},'deadline'),({},'duplicate'),({},'limit')]
  for change,kind in cases:
   m=mock(); x=dict(a); x.update(change)
   if kind=='reserved': m['offers'][a['unit']]=now
   if kind=='missing': m['inventory']['units']=[]
   if kind=='deadline': m['now']=4102444800
   if kind=='duplicate': m['archive'][a['unit']]={'status':'settled'}
   if kind=='limit':
    m['offers'][b['unit']]=now
    ns=run.__globals__; original=ns['LIMIT']; ns['LIMIT']=1203399
   try: assert 'error' in run(dict(x,_mock=m),kit)
   finally:
    if kind=='limit': ns['LIMIT']=original
  logic={}; tests={}
  p=Path('tools/checkout_offer/logic.py'); q=Path('tools/checkout_offer/test.py')
  exec(compile(p.read_text(),str(p),'exec'),logic)
  exec(compile(q.read_text(),str(q),'exec'),tests)
  tests['test'](logic['run'],kit)
 finally: kit.sign_jwt=old
