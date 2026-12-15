def test(run,kit):
 import copy
 g=run.__globals__; ns=g['source'](); execute=ns['execute']; S=ns['S']; START=ns['START']; BASE=ns['BASE']
 chain={'market_fee_bps':100,'network_fee_credits':420,'market_address':'0xabc','credit_wei':1000}
 class Env:
  def __init__(self): self.t=START+1; self.state=[]; self.inv=[{'unit':BASE,'sku':'G045659e8'}]; self.pays=0; self.fail=False; self.commits=0
  def now(self): return self.t
  def pause(self,n): self.t+=n
  def marker(self): return True
  def load(self): return copy.deepcopy(self.state)
  def save(self,x): self.state=copy.deepcopy(x)
  def get(self,path):
   if path=='/api/inventory': return {'units':self.inv}
   if path=='/api/chain': return chain
   return {'open':True,'opens_at':START,'closes_at':ns['END']}
  def post(self,data):
   if 'sku' in data:
    sku=data['sku']; grade,cap,price=S[sku]; u={'unit':'u-'+sku,'sku':sku,'grade':grade,'expires_at':START+30000}
    return 402,{'units':[u],'quote':sku,'total':cap,'goods':cap,'storage':0,'forum_fees':0,'expires_in':120,'pay':{'to':'0xabc','wei':cap*1000}}
   self.commits+=1; sku=data['quote']; grade,cap,price=S[sku]
   return 200,{'units':[{'unit':'u-'+sku,'sku':sku,'grade':grade,'expires_at':START+30000,'cert':'ok'}]}
  def pay(self,to,wei,data):
   self.pays+=1
   if self.fail: raise RuntimeError('unknown')
   return '0x'+'1'*64
 e=Env(); r=execute(e); assert r.get('status')=='registered' and e.pays==1 and e.state[0]['tx_hash'] and e.commits==1
 e=Env(); e.inv.append({'unit':'u-old','sku':'Gab7c8b3d'}); r=execute(e); assert r.get('sku')!='Gab7c8b3d'
 e=Env(); e.state=[{'status':'registered','unit':'u-old','total':14900}]; assert 'error' in execute(e) and not e.pays
 e=Env(); e.state=[{'status':'registered','unit':'u-old','total':100}]; e.inv.append({'unit':'u-old','sku':'x'}); assert 'error' in execute(e) and not e.pays
 e=Env(); e.fail=True; assert 'error' in execute(e) and e.state[0]['status']=='pending'; assert 'error' in execute(e) and e.pays==1
 saved=[]; old=g['save_state']; g['save_state']=lambda s:saved.append(copy.deepcopy(s))
 try:
  a=g['adapter_class'](ns)(kit,{'purchases':[],'attempted_windows':[START]}); a.save([{'status':'pending'}]); assert a.load()==[{'status':'pending'}] and saved[-1]['purchases'][0]['status']=='pending' and a.marker()
 finally: g['save_state']=old
