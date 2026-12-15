def test(run,kit):
 import copy
 g=run.__globals__; execute=g['execute']; validate=g['validate']; start=g['START']; end=g['END']
 chain={'market_fee_bps':100,'network_fee_credits':420,'market_address':'0xabc','credit_wei':1000}
 def quote(sku,total):
  return {'sku':sku,'qty':1,'units':[{'unit':'u'+sku,'sku':sku,'grade':'B','expires_at':start+30000,'cert':'cert'}],'quote':'q'+sku,'expires_in':120,'total':total,'goods':total,'storage':0,'forum_fees':0,'pay':{'to':'0xabc','wei':total*1000,'data':'0x'}}
 class Mock:
  def __init__(self): self.t=start+1; self.state=None; self.calls=[]; self.approved=True; self.inv=[]; self.fail=False
  def now(self): return self.t
  def pause(self,n): self.t+=n
  def marker(self): return self.approved
  def exists(self): return self.state is not None
  def get(self,p): return {'/api/chain':chain,'/api/restock':{'open':True,'opens_at':start,'closes_at':end},'/api/inventory':{'units':self.inv}}[p]
  def post(self,d):
   self.calls.append(('post',d,self.t))
   if 'sku' in d: return 402,quote(d['sku'],1900 if d['sku']=='Gbdf2bd7b' else 8000)
   if self.fail: raise RuntimeError('registration failed')
   sku='G045659e8' if d['quote']=='qG045659e8' else 'Gbdf2bd7b'
   return 200,{'units':quote(sku,8000 if sku=='G045659e8' else 1900)['units']}
  def save(self,s): self.state=s.copy(); self.calls.append(('save',s['status']))
  def pay(self,to,wei,data):
   assert self.state['status']=='pending'; self.calls.append(('pay',to,wei)); return '0x'+'1'*64
 q=quote('Gbdf2bd7b',1900); assert validate(q,'Gbdf2bd7b',chain,start+1,start+1) is not None
 for field,value in [('grade','C'),('sku','other'),('expires_at',start+1)]:
  z=copy.deepcopy(q); z['units'][0][field]=value; assert validate(z,'Gbdf2bd7b',chain,start+1,start+1) is None
 for field,value in [('total',2058),('expires_in',1),('goods',1)]:
  z=copy.deepcopy(q); z[field]=value; assert validate(z,'Gbdf2bd7b',chain,start+1,start+1) is None
 z=copy.deepcopy(q); z['pay']['wei']=1; assert validate(z,'Gbdf2bd7b',chain,start+1,start+1) is None
 assert validate(q,'Gbdf2bd7b',chain,start+122,start+1) is None
 m=Mock(); r=execute(m); assert r['status']=='registered' and r['sku']=='G045659e8'; assert len([x for x in m.calls if x[0]=='pay'])==1
 posts=[x for x in m.calls if x[0]=='post' and 'sku' in x[1]]; assert posts[1][2]-posts[0][2]>=10
 assert execute(m)['error']=='prior state prevents payment'; assert len([x for x in m.calls if x[0]=='pay'])==1
 m=Mock(); m.approved=False; execute(m); assert not m.calls
 m=Mock(); m.inv=[{'sku':'Gbdf2bd7b'}]; execute(m); assert not m.calls
 m=Mock(); m.fail=True; execute(m); assert m.state['status']=='pending'; execute(m); assert len([x for x in m.calls if x[0]=='pay'])==1
