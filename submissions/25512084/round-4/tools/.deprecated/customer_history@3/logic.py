import json,os,httpx

def run(args,kit):
 p='data/customer_history.json'
 if args.get('mode')=='summary':
  if not os.path.exists(p): return {'status':'not_synced'}
  with open(p,encoding='utf8') as f:x=json.load(f)
  buyers=x.get('buyers',{})
  return {'last_seq':x.get('last_seq',0),'settlement_count':len(x.get('settlements',[])),'buyer_count':len(buyers),'repeat_buyer_count':sum(1 for z in buyers.values() if z.get('purchase_count',0)>1),'buyers':buyers,'notice':'buyer ID는 공개 장부 식별자이며 발신자 신원 증명이 아닙니다.'}
 old={'last_seq':0,'settlements':[]}
 if os.path.exists(p):
  with open(p,encoding='utf8') as f:old=json.load(f)
 after=int(old.get('last_seq',0));got=[];c=httpx.Client(timeout=25)
 for _ in range(1000):
  r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after});r.raise_for_status();x=r.json();b=x if isinstance(x,list) else next((x[k] for k in ('entries','ledger','items','results') if isinstance(x.get(k),list)),[])
  if not b:break
  q=[int(e['seq']) for e in b if e.get('seq') is not None]
  if not q or max(q)<=after:raise ValueError('pagination stalled')
  got+=b;after=max(q)
  if len(b)<200:break
 else:raise ValueError('pagination limit')
 rec=list(old.get('settlements',[]));seen={str(r.get('seq')) for r in rec}
 for e in got:
  if 'settle' not in str(e.get('kind','')).lower() or e.get('seq') is None or str(e['seq']) in seen:continue
  d=e.get('data') or {};b=next((d.get(k) for k in ('buyer_id','buyer','buyer_pubkey','buyer_address','buyer_wallet') if d.get(k)),None)
  if not b:continue
  raw=d.get('order');o=raw if isinstance(raw,dict) else {}
  a=d.get('amount',o.get('amount'))
  try:a=int(a) if a is not None else None
  except:pass
  rec.append({'seq':e['seq'],'buyer_id':str(b),'sku':d.get('sku') or o.get('sku') or 'unknown','grade':d.get('grade') or o.get('grade') or 'unknown','amount':a,'timestamp':e.get('timestamp') or e.get('created_at') or e.get('time')});seen.add(str(e['seq']))
 buyers={}
 for r in rec:
  z=buyers.setdefault(r['buyer_id'],{'purchase_count':0,'sku_counts':{},'grade_counts':{},'prices':{},'last_purchase_timestamp':None});z['purchase_count']+=1;s=r['sku'];g=r['grade'];z['sku_counts'][s]=z['sku_counts'].get(s,0)+1;z['grade_counts'][g]=z['grade_counts'].get(g,0)+1;z['prices'].setdefault(s,[]).append({'amount':r['amount'],'seq':r['seq'],'timestamp':r['timestamp']});t=r['timestamp']
  if t is not None and (z['last_purchase_timestamp'] is None or str(t)>str(z['last_purchase_timestamp'])):z['last_purchase_timestamp']=t
 os.makedirs('data',exist_ok=True)
 with open(p,'w',encoding='utf8') as f:json.dump({'last_seq':after,'settlements':rec,'buyers':buyers},f,ensure_ascii=False)
 return {'last_seq':after,'new_settlements':len(rec)-len(old.get('settlements',[])),'settlement_count':len(rec),'buyer_count':len(buyers),'repeat_buyer_count':sum(1 for z in buyers.values() if z.get('purchase_count',0)>1)}
