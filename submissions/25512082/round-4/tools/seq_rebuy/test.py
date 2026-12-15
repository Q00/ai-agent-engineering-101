def test(run,kit):
 import copy
 g=run.__globals__; execute=g['execute']; validate=g['validate']; start=1796048591; end=1796048771
 chain={'market_fee_bps':100,'network_fee_credits':420,'market_address':'0xabc','credit_wei':1000}
 def quote(sku,total):
  return {'sku':sku,'qty':1,'units':[{'unit':'u'+sku,'sku':sku,'grade':'B','expires_at':start+30000}],'quote':'q'+sku,'expires_in':120,'total':total,'goods':total,'storage':0,'forum_fees':0,'pay':{'to':'0xabc','wei':total*1000}}
 water='Gbdf2bd7b'; fish='G045659e8'
 assert validate(quote(water,2057),water,chain,start,start,end)==300
 assert validate(quote(water,2058),water,chain,start,start,end) is None
 assert validate(quote(fish,8331),fish,chain,start,start,end)==301
 bad=quote(water,2057); bad['pay']['to']='0xdef'; assert validate(bad,water,chain,start,start,end) is None
 bad=quote(water,2057); bad['units'][0]['expires_at']=start+25199; assert validate(bad,water,chain,start,start,end) is None
 class Env:
  def __init__(self): self.t=start; self.state=None; self.pays=0; self.saved=[]
  def now(self): return self.t
  def marker(self): return {'start':start,'end':end}
  def exists(self): return self.state is not None
  def pause(self,n): self.t+=n
  def get(self,path): return {'/api/chain':chain,'/api/restock':{'open':True,'opens_at':start,'closes_at':end},'/api/inventory':{'units':[]}}[path]
  def post(self,data):
   if 'sku' in data: return 402,quote(data['sku'],2057 if data['sku']==water else 8331)
   assert self.state['status']=='pending' and self.state['tx_hash']==data['tx_hash']
   u=quote(fish,8331)['units'][0]; u['cert']='cert'; return 200,{'units':[u]}
  def save(self,obj): self.state=copy.deepcopy(obj); self.saved.append(copy.deepcopy(obj))
  def pay(self,to,wei,data): self.pays+=1; return '0x'+'1'*64
 e=Env(); result=execute(e); assert result['status']=='registered' and result['sku']==fish and e.pays==1
 assert any(x.get('status')=='pending' and x.get('tx_hash') for x in e.saved)
 assert 'error' in execute(e) and e.pays==1
 e=Env(); e.marker=lambda: None; assert 'error' in execute(e) and e.pays==0
 e=Env(); original=e.get; e.get=lambda p: {'open':False,'opens_at':start,'closes_at':end} if p=='/api/restock' else original(p); assert 'error' in execute(e) and e.pays==0
