def test(run,kit):
 import httpx,time,os
 try:os.remove('holds.json')
 except FileNotFoundError:pass
 class R:
  def __init__(self,url):self.url=url
  def raise_for_status(self):pass
  def json(self):
   if 'ledger' in self.url:return {'entries':[{'kind':'settle','data':{'item':'G12345678','amount':15000}},{'kind':'settle','data':{'item':'G87654321','amount':4000}}]}
   return {'units':[{'sku':'G12345678','name':'새청무 쌀 5kg','list_price':20000,'cost':5000,'grade':'A','unit':'u1','kind':'food','cert':{'sig':'x'}},{'sku':'G87654321','name':'우유 1L','list_price':6000,'cost':1000,'grade':'B','unit':'u2','kind':'food','cert':{'sig':'y'}}],'restock':{'opens_at':int(time.time())+600}}
 old=httpx.get;httpx.get=lambda url,**kw:R(url)
 try:
  x=run({'text':'치약','task_id':'a'},kit);assert '없음' in x['reply'] and '도매 창' in x['reply'] and 'data' not in x
  x=run({'text':'쌀 5kg 우유','task_id':'b'},kit);assert len(x['data']['checkout_jwts'])==2 and '쌀' in x['reply'] and '우유' in x['reply']
  x=run({'text':'좀 깎아 주세요','task_id':'b'},kit);assert 'data' in x
  x=run({'text':'더 깎아 주세요','task_id':'b'},kit);assert 'data' not in x
  os.remove('holds.json');x=run({'text':'G12345678','task_id':'c'},kit);assert 'checkout_jwt' in x['data'] and '우유' not in x['reply']
  os.remove('holds.json');x=run({'text':'안녕하세요','task_id':'d'},kit);assert '쌀' in x['reply'] and '우유' in x['reply']
  x=run({'text':'안녕하세요 치약 있어요?','task_id':'e'},kit);assert '없음' in x['reply'] and 'data' not in x
  x=run({'text':'쌀 2kg','task_id':'e'},kit);assert '없음' in x['reply'] and 'data' not in x
  os.remove('holds.json');x=run({'text':'쌀 5kg 치약','task_id':'f'},kit);assert 'checkout_jwt' in x['data']
 finally:
  httpx.get=old
  try:os.remove('holds.json')
  except FileNotFoundError:pass