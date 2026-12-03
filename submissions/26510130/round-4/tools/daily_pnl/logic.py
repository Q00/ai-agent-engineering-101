import json,time,datetime,os,httpx

def run(args,kit):
 now=time.time(); tz=datetime.timezone(datetime.timedelta(hours=9)); dt=datetime.datetime.fromtimestamp(now,tz); start=dt.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
 try:
  with open('our_urls.json',encoding='utf-8') as f: urls={str(x).rstrip('/') for x in json.load(f)}
 except (OSError,ValueError): return {'error':'our_urls.json 필요'}
 urls.add(kit.shop_url.rstrip('/')); entries=[]; after=-15000
 with httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
  while True:
   r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
   if not isinstance(page,list):raise ValueError('ledger format')
   entries.extend(page)
   if len(page)<500:break
   nxt=page[-1]['seq']
   if nxt==after:raise ValueError('ledger stalled')
   after=nxt
  rows=[e for e in entries if e.get('round')==4 and start<=e.get('ts',0)<=now]
  own=[]; unresolved=0
  for e in rows:
   d=e.get('data') or {}; shop=str(d.get('shop') or d.get('url') or '').rstrip('/')
   if shop not in urls:continue
   if e.get('kind')=='settle' and d.get('sealed'):
    r=c.get(kit.market+'/api/ledger/sealed',params={'seq':e['seq']})
    if r.status_code==200:
     z=r.json(); extra=z.get('data',z) if isinstance(z,dict) else {}; d={**d,**extra}
    if not isinstance(d.get('amount'),(int,float)):unresolved+=1
   own.append((e,d))
 sales=[d for e,d in own if e.get('kind')=='settle']; supplies=[d for e,d in own if e.get('kind')=='supply']; expires=[d for e,d in own if e.get('kind') in ('expire','expired')]
 def total(ds,key):return sum(d[key] for d in ds if isinstance(d.get(key),(int,float)))
 complete=bool(entries and min(e.get('ts',now) for e in entries)<=start) or (entries and entries[0].get('seq',1)<=1)
 result={'date_kst':dt.date().isoformat(),'since':start,'through':now,'ledger_complete_since_midnight':bool(complete),'sales_count':len(sales),'revenue_known':total(sales,'amount'),'sealed_sales_unresolved':unresolved,'shop_fee_known':total(sales,'shop_fee'),'supply_records':len(supplies),'supply_total_known':total(supplies,'total'),'expired_records':len(expires),'expired_cost_known':total(expires,'cost'),'warning':'원장에 기록되지 않거나 필드가 다른 매입·폐기·보관료·환불은 누락될 수 있어 순이익 확정값이 아닙니다.'}
 if args.get('execute'):
  try:
   with open('daily_pnl_state.json',encoding='utf-8') as f:state=json.load(f)
  except (OSError,ValueError):state={}
  if now-state.get('last',0)<21600:result['recorded']=False;result['next_at']=state['last']+21600
  else:
   with open('notes.md','a',encoding='utf-8') as f:f.write('\n### 일일 손익 '+dt.isoformat()+'\n'+json.dumps(result,ensure_ascii=False)+'\n')
   with open('daily_pnl_state.json','w',encoding='utf-8') as f:json.dump({'last':now},f)
   result['recorded']=True
 return result
