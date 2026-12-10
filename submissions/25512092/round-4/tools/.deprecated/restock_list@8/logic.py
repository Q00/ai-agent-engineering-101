import json,time,httpx
def run(a,k):
 t=time.time(); cap=int(a.get('max_spend',30000)); u=k.market.rstrip('/'); h={'authorization':'Bearer '+k.token('shop')}; w={'open':True,'closes_at':t+180}
 if not k.testing:w=httpx.get(u+'/api/restock',timeout=15).json()
 if not w.get('open'):return {'ok':False,'error':'window closed','window':w}
 inv=a.get('_inventory')
 if inv is None:inv=httpx.get(u+'/api/inventory',headers=h,timeout=15).json()['units']
 rv=a.get('_reserved',{}); busy={x for x,v in rv.items() if v.get('until',0)>time.time()}; held={}
 for x in inv:
  if (x.get('expires_at') or 9e12)>time.time() and x['unit'] not in busy:held[x['sku']]=held.get(x['sku'],0)+1
 shelf=a.get('_shelf',{}); med=a.get('_med',{}); prices=a.get('_price',{}); grades=a.get('_grade',{}); out=[]; spent=0
 def call(b):
  if k.testing:
   if 'quote' in b:return type('R',(),{'status_code':200,'json':lambda s:{}})()
   g=grades.get(b['sku'],'B'); g=g.pop(0) if isinstance(g,list) else g; p=prices.get(b['sku'],1000)*b['qty']; return type('R',(),{'status_code':402,'text':'','json':lambda s:{'quote':'q','total':p,'goods':p,'pay':{'to':'0x0','wei':'1000','data':'0x'},'units':[{'grade':g[i%len(g)],'kind':'food'} for i in range(b['qty'])]}})()
  return httpx.post(u+'/api/supply',json=b,headers=h,timeout=30)
 for it in a.get('items',[]):
  s=it['sku']; q=max(0,int(it.get('target',it.get('qty',1)))-held.get(s,0)); r={'sku':s,'held':held.get(s,0),'qty':q,'spent':0}
  if not q:r['result']='enough';out.append(r);continue
  est=int(it.get('est_cost',0)); rem=cap-spent
  if est and rem<est:r['result']='skipped_budget';out.append(r);continue
  q=min(q,rem//est) if est else q
  if not q:r['result']='skipped_budget';out.append(r);continue
  if time.time()-t+16>140:r['result']='skipped_time';out.append(r);continue
  z=call({'sku':s,'qty':q}); b=z.json() if z.status_code==402 else {}
  if z.status_code!=402:r['result']='failed_quote';out.append(r);continue
  total=int(b.get('total',0)); unit=total/q if q else 0; top=est*1.15 if est else 10**9
  if unit>top:r['result']='skipped_price';r['unit_price']=round(unit);out.append(r);continue
  if shelf.get(s,0)<=96:
   good=sum(x.get('grade')!='C' and x.get('kind')!='goods' for x in b.get('units',[]))
   if good<q:
    if good<1:r['result']='skipped_grade';out.append(r);continue
    q=good;r['requote']=True;z=call({'sku':s,'qty':q});b=z.json();total=int(b.get('total',0))
  r['qty']=q;r['total']=total;r['tx_hash']=k.pay(b['pay']['to'],int(b['pay']['wei']),b['pay'].get('data','0x'),'shop'); c=call({'quote':b.get('quote'),'tx_hash':r['tx_hash']});r['result']='bought' if c.status_code in (200,201) else 'failed_confirm'
  if r['result']=='bought':r['spent']=total;spent+=total
  out.append(r)
 if not k.testing:
  with open('restock_log.jsonl','a',encoding='utf-8') as f:
   for r in out:f.write(json.dumps(dict(r,ts=int(time.time())),ensure_ascii=False)+'\n')
 return {'ok':True,'spent':spent,'results':out}