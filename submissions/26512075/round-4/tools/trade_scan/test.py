from logic import summarize

def test(run,kit):
 for n in (0,3001,True):
  try: run({'limit':n},kit); assert False
  except ValueError: pass
 rows=[{'seq':1,'kind':'settle','data':{'shop':'me','sku':'x','price':5,'unit':'u'}},{'seq':2,'kind':'settle','data':{'shop':'me','sealed':'hash'}},{'seq':3,'kind':'settle','data':{'shop':'other','sealed':'hash'}},{'seq':4,'kind':'supply','data':{'shop':'me'}}]
 a=summarize(rows,[{'sku':'x','name':'침대'}],['침대'],'me'); assert a['top'][0]['count']==1 and a['top'][0]['examples'][0]['qty']==1 and a['sealed_settlements']==2
 assert a['own_settlements_in_scanned_entries']==2 and a['own_sealed_in_scanned_entries']==1
 assert summarize(rows,[],['없는 상품'],'me')['own_settlements_in_scanned_entries']==2
