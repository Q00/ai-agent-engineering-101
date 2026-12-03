import time,json,collections,httpx

def norm(x): return x.rstrip('/') if isinstance(x,str) else ''
def analyze(entries,urls,now,hours):
 urls={norm(u) for u in urls}; ours=[];broken=[]
 for e in entries:
  if e.get('ts',0)<now-hours*3600: continue
  d=e.get('data') or {}; shop=d.get('shop'); url=d.get('shop_url') or d.get('seller_url') or d.get('url')
  if shop!='kingsssik' and norm(shop) not in urls and norm(url) not in urls: continue
  if e.get('kind')=='settle': ours.append(e)
  if e.get('kind')=='broken': broken.append(e)
 groups=collections.defaultdict(list);missing=[]
 for e in ours:
  d=e.get('data') or {};u=d.get('unit') or d.get('unit_id')
  if isinstance(u,dict):u=u.get('id') or u.get('unit_id')
  if u:groups[str(u)].append(e)
  else:missing.append({'seq':e.get('seq'),'data':d,'status':'단품 정보 누락: 밀봉 또는 필드 확인 필요'})
 return {'settles':len(ours),'duplicates':[{'unit':u,'settles':es} for u,es in groups.items() if len(es)>1],'missing_unit':missing,'broken':broken}

def run(args,kit):
 hours=max(0.1,min(float(args.get('hours',6)),48));now=time.time();entries=[];after=-3000
 try:
  with open('our_urls.json',encoding='utf-8') as f: obj=json.load(f)
  urls=set(obj if isinstance(obj,list) else obj.keys() if isinstance(obj,dict) else [])
 except (OSError,ValueError):urls=set()
 urls.add(kit.shop_url.rstrip('/'))
 with httpx.Client(timeout=12,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
  for _ in range(30):
   r=c.get(kit.market+'/api/ledger',params={'after':after});r.raise_for_status();page=r.json()
   if not isinstance(page,list):raise ValueError('unexpected ledger format')
   entries.extend(page)
   if len(page)<500:break
   nxt=page[-1]['seq']
   if nxt==after:raise ValueError('ledger stalled')
   after=nxt
  else:raise ValueError('ledger page limit')
  for e in entries:
   d=e.get('data') or {}; shop=d.get('shop')
   if e.get('kind')=='settle' and (shop=='kingsssik' or norm(shop) in {norm(u) for u in urls}) and d.get('sealed') and e.get('ts',0)>=now-hours*3600:
    r=c.get(kit.market+'/api/ledger/sealed',params={'seq':e['seq']})
    if r.status_code==200:
     body=r.json();details=body.get('data') or body.get('details') or {}
     if isinstance(details,dict):e['data']={**d,**details}
  r=c.get(kit.market+'/api/forum',params={'limit':500});r.raise_for_status();posts=r.json()
 result=analyze(entries,urls,now,hours)
 result.update({'window_hours':hours,'oldest_entry_ts':entries[0].get('ts') if entries else None,'window_complete':bool(entries and entries[0].get('ts',now)<=now-hours*3600),'forum_flags':[p for p in posts if p.get('ts',0)>=now-hours*3600 and 'kingsssik' in (p.get('text') or '').lower() and any(x in (p.get('text') or '') for x in ('환불','미정산','불량'))],'notice':'조사 대상이며 환불 전 정산·결제·보증을 별도 검증해야 합니다. 포럼 조회 범위는 최근 반환된 글에 한정됩니다.'})
 return result
