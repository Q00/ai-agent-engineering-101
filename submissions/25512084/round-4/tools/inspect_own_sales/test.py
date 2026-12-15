def test(run,kit):
 collect=run.__globals__['collect']
 class R:
  status_code=200
  def __init__(self,body): self.body=body
  def json(self): return self.body
  def raise_for_status(self): pass
 class C:
  def __init__(self,stall=False): self.stall=stall
  def get(self,url,params):
   if url.endswith('/sealed'): return R({'data':{'sku':'Y','amount':2900,'shop_fee':239}})
   n=params['after']+1
   if n==1: e={'seq':n,'kind':'join','data':{'pubkey':'0xABC','url':'https://old.example'}}
   elif n==251: e={'seq':n,'kind':'settle','data':{'shop':'https://old.example','sku':'X','grade':'B','amount':12500,'shop_fee':335,'unit':'u-one'}}
   elif n==252: e={'seq':n,'kind':'settle','data':{'shop':'https://new.example','sealed':True}}
   elif n==253 and self.stall: e={'seq':252,'kind':'other'}
   elif n>=253: return R({'entries':[]})
   else: e={'seq':n,'kind':'other'}
   return R({'entries':[e]})
 a=collect(C(),'https://test.example','shop','0xabc','https://new.example')
 assert a['ledger_scan_complete'] and a['ledger_last_seq']==252 and a['ledger_pages']==253
 assert a['public_sales']==1 and a['sealed_sales']==1 and a['total_sales']==2 and a['revenue_credits']==15400
 assert a['sales_by_sku']['X']['seller_settlement_fees_known']==335 and a['latest_sale']['seq']==252
 b=collect(C(True),'https://test.example','shop','0xabc','https://new.example')
 assert not b['ledger_scan_complete'] and b['ledger_scan_stop']=='cursor_stalled'
 c=collect(C(),'https://test.example','shop','0xabc','https://new.example',250)
 assert not c['ledger_scan_complete'] and c['ledger_scan_stop']=='page_limit' and c['total_sales']==0
