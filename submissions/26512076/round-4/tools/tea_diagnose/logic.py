import httpx, time, glob, json, os

def run(args,kit):
 if kit.testing: return {'ok':True}
 h={'Authorization':'Bearer '+kit.token('shop')}; base=kit.market.rstrip('/')
 try:
  with httpx.Client(timeout=15,headers=h) as c:
   p=c.get(base+'/api/forum',params={'role':'buyer','limit':30}); p.raise_for_status(); posts=p.json()
   r=c.get(base+'/api/inventory'); r.raise_for_status(); units=r.json()['units']
  req=('찾고있','찾습니다','찾아요','구합니다','사고싶','파는곳','파는가게','파나요','재고있','어디서살','어디서구')
  skip=('환불','불만','후기','구매했','샀','안사','사지않','판매합니다','팔아요','구했','찾았','해결','품절됐')
  matches=[]
  for p in posts:
   t=''.join(str(p.get('text','')).casefold().split())
   if not any(x in t for x in ('g0746760c','둥굴레차','둥글레차')): continue
   reasons=[]
   if p.get('author') in (None,'',kit.name): reasons.append('author')
   if p.get('role','buyer')!='buyer': reasons.append('role')
   if p.get('thread') not in (None,0,'',p.get('id')): reasons.append('thread')
   if not str(p.get('id','')).isascii() or not str(p.get('id','')).isdigit(): reasons.append('id')
   if not any(x in t for x in req): reasons.append('요청어 없음')
   reasons += ['제외어:'+x for x in skip if x in t]
   path='logs/forum-offers/'+str(p.get('id'))+'.jsonl'
   if os.path.exists(path): reasons.append('기존 시도 마커')
   matches.append({'id':p.get('id'),'text':p.get('text'),'reasons':reasons})
  stock=[]
  for u in units:
   if u.get('sku')=='G0746760c':
    stock.append({'unit':u.get('unit'),'grade':u.get('grade'),'status':u.get('status'),'expires_at':u.get('expires_at'),'valid':bool(u.get('unit') and u.get('grade')!='expired' and u.get('status') not in ('sold','settled','expired') and (u.get('expires_at') is None or u['expires_at']>time.time()))})
  markers=[]
  for path in glob.glob('logs/forum-offers/*.jsonl'):
   with open(path,encoding='utf8') as f: markers.append({'file':path,'records':f.read()[:1000]})
  sales=[]
  for path in ['logs/sales-attempts.jsonl']+glob.glob('logs/*ledger*'):
   try:
    with open(path,encoding='utf8') as f:
     for line in f:
      if any(x in line.casefold() for x in ('g0746760c','둥굴레차','둥글레차')): sales.append(line[:1200])
   except FileNotFoundError: pass
  return {'sample':len(posts),'tea_posts':matches,'stock':stock,'markers':markers,'tea_sales_records':sales[-30:]}
 except Exception as e: return {'error':type(e).__name__+': '+str(e)}
