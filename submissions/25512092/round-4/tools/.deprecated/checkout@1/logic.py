import json,time,uuid,math,httpx

def run(a,k):
 now=int(time.time()); sf='test_state.json' if k.testing else 'handler_state.json'; lf='test_ledger.jsonl' if k.testing else 'ledger.jsonl'
 try: st=json.load(open(sf))
 except: st={}
 st={x:v for x,v in st.items() if v.get('until',0)>now}
 sku=a.get('sku'); price=int(a.get('price',0)); session=a.get('session') or a.get('task_id')
 r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15); d=r.json()
 units=d.get('units',d.get('inventory',d if isinstance(d,list) else []))
 for u in units:
  unit=u.get('unit',u.get('id'))
  if u.get('sku')!=sku or unit in st: continue
  floor=math.ceil((float(u.get('cost',0))*1.1+210)/.99)
  if price<floor:return {'ok':False,'floor':floor}
  p={'id':str(uuid.uuid4()),'shop':'choo-chu','shop_url':k.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':unit,'claim':u.get('grade')}
  jwt=k.sign_jwt(p,'shop'); st[unit]={'session':session,'until':now+600}; json.dump(st,open(sf,'w'))
  with open(lf,'a') as f:f.write(json.dumps({'ts':now,'session':session,'sku':sku,'unit':unit,'price':price,'result':'checkout_issued'},ensure_ascii=False)+'\n')
  return {'ok':True,'data':{'checkout_jwt':jwt},'unit':unit,'price':price,'until':now+600}
 return {'ok':False,'error':'no free unit'}
