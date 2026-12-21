import json,time,statistics,collections,math,os,httpx,datetime

def run(args,kit):
 now=time.time(); inv=args.get('_inventory') if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=12).json()
 groups=collections.defaultdict(list); today=[]; start=datetime.datetime.fromtimestamp(now,datetime.timezone(datetime.timedelta(hours=9))).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
 rows=args.get('_rows',[]) if kit.testing else (json.loads(x) for x in open('data/ledger.jsonl',encoding='utf-8'))
 for r in rows:
  if r.get('kind',r.get('type'))!='settle':continue
  d=r.get('data') or {}; ts=r.get('ts',0)
  if ts>=start and d.get('shop','').rstrip('/')==kit.shop_url.rstrip('/'):today.append({'seq':r.get('seq'),'sealed':bool(d.get('sealed'))})
  if ts>=now-86400 and not d.get('sealed') and d.get('sku') and d.get('grade') in ('A','B','C') and isinstance(d.get('amount'),(int,float)) and d['amount']>0:groups[(d['sku'],d['grade'])].append((d['amount'],r.get('seq')))
 out=[]
 for u in inv.get('units',[]):
  key=(u.get('sku'),u.get('grade'))
  if any(z['sku']==key[0] and z['grade']==key[1] for z in out):continue
  a=groups[key]; med=statistics.median(x[0] for x in a) if a else None
  out.append({'sku':key[0],'grade':key[1],'name':u.get('name'),'n':len(a),'median':med,'candidate':math.floor(med*0.7) if med else None,'evidence_seq':[x[1] for x in a[-5:]]})
 result={'ts':now,'groups':out,'today_shop_settlements':today,'note':'공개 정산만 포함; 봉인 거래는 가격 표본에서 제외'}
 if not kit.testing:
  os.makedirs('data',exist_ok=True)
  with open('data/discount_analysis.json','w',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False)
 return result