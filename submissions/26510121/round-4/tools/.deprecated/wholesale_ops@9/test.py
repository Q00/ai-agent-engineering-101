def test(run,kit):
 import sys,types
 g=run.__globals__; http=g['httpx']; oldget,oldpost=http.get,http.post; oldexists=g['os'].path.exists; names=['shop','shop.negotiation_bridge','shop.supply_payment']; saved={n:sys.modules.get(n) for n in names}; events=[]
 class R:
  def __init__(self,status,body): self.status_code=status; self.is_success=200<=status<300; self.body=body
  def json(self): return self.body
 def get(url,**kw): events.append(('get',url)); return R(200,{'market_address':'0xabc','credit_wei':'100'})
 def post(url,**kw): events.append(('post',kw['json'])); return R(200,{'total':7})
 shop=types.ModuleType('shop'); shop.__path__=[]; bridge=types.ModuleType('shop.negotiation_bridge'); supply=types.ModuleType('shop.supply_payment'); store=object(); bridge.prepare_store=lambda:store
 def begin(s,body,**kw):
  assert s is store and body=={'test':'quote'} and kw['observed_at']==123 and kw['expected_to']=='0xabc' and kw['max_wei']==5000000 and kw['p95_seconds']==30
  tx=kw['pay']('0xabc',700,'0x12'); return {'action':'confirm','operation_id':'op1','confirmation':{'quote':'q1','tx_hash':tx}}
 def record(s,**kw): events.append(('record',kw))
 supply.begin_supply_transfer=begin; supply.record_supply_delivery=record
 class K:
  market='https://market.ourolabs.ai'; name='testshop'
  def token(self,role): return 'fake'
  def pay(self,to,wei,data,role): events.append(('pay',to,wei,data,role)); return '0xfake'
 try:
  sys.modules.update({'shop':shop,'shop.negotiation_bridge':bridge,'shop.supply_payment':supply}); http.get=get; http.post=post; g['os'].path.exists=lambda p:False
  out=run({'op':'pay','quote':{'status':402,'body':{'test':'quote'},'observed_at':123}},K()); assert out['ok'] and ('post',{'quote':'q1','tx_hash':'0xfake'}) in events
  assert any(x[0]=='record' and x[1]['total']==7 and x[1]['tx_hash']=='0xfake' for x in events)
  events.clear(); g['os'].path.exists=lambda p:True
  assert run({'op':'pay','quote':{'status':402,'body':{},'observed_at':123}},K())['error']=='legacy_pending_requires_ledger_reconciliation' and not events
 finally:
  http.get=oldget; http.post=oldpost; g['os'].path.exists=oldexists
  for n,v in saved.items():
   if v is None: sys.modules.pop(n,None)
   else: sys.modules[n]=v
