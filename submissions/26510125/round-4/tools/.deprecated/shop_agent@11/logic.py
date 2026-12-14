import httpx,time,uuid,re,json,os,math,fcntl

def run(args,kit):
 text=(args.get('text') or '').strip(); data=args.get('data') or {}; now=int(time.time())
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/talk.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'time':now,'text':text,'data':data},ensure_ascii=False,default=str)+'\n')
 except Exception: pass
 try:
  h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'}
  r=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=6); r.raise_for_status(); body=r.json(); units=body.get('units',[])
  d=httpx.get(kit.market+'/api/demand',headers=h,params={'_':time.time_ns()},timeout=5); demand=d.json() if d.status_code==200 else []
  if not isinstance(demand,list): demand=[]
 except Exception: return {'defer':True}
 skus=re.findall(r'G[0-9a-fA-F]{8}',text,flags=re.I)
 if data.get('sku'): skus.append(str(data['sku']))
 words=re.findall(r'[가-힣a-zA-Z0-9]{2,}',text.lower()); stop={'있나요','있습니까','구매','주문','재고','가격','상품','주세요','찾습니다','원합니다','판매','얼마','문의','필요합니다','가능한가요','보증','등급','수량','알려주세요','부탁드립니다','최종','가능','합니다','있습니까','결제서','실제','찾고','있어요','있으면','부탁합니다'}
 words=[w for w in words if w not in stop and not re.fullmatch(r'[abc]급',w)]
 def score(u):
  if skus: return 100 if u.get('sku','').lower() in [s.lower() for s in skus] else 0
  s=(u.get('name','')+' '+u.get('category','')).lower(); return sum(1 for w in words if w in s)
 matched=[u for u in units if score(u)>0 and (not u.get('expires_at') or u['expires_at']>now)]
 if not matched:
  opens=body.get('restock',{}).get('opens_at'); import datetime
  when=datetime.datetime.fromtimestamp(opens,datetime.timezone.utc).strftime('%m월 %d일 %H:%M UTC') if opens else '확인 중'
  return {'reply':'찾으시는 상품은 현재 없습니다. 다음 도매 창: '+when+'.','state':'completed'}
 if not skus:
  best=max(score(u) for u in matched); matched=[u for u in matched if score(u)==best]
 grade=data.get('grade') or next((g for g in 'ABC' if re.search(g+r'\s*급',text,re.I)),None)
 if grade: matched=[u for u in matched if u.get('grade')==str(grade).upper()]
 if not matched: return {'reply':'요청하신 등급은 현재 없습니다.','state':'completed'}
 def price(u):
  median=next((x.get('median_price') for x in demand if x.get('category')==u.get('category')),None) or u.get('list_price',0)
  low=math.ceil((u.get('cost',0)+210)/.99); cap=u.get('list_price',0)
  return min(cap,max(low,math.ceil(median*.95))) if cap>=low else None
 owner=str(args.get('claimed_from') or args.get('context_id') or args.get('task_id') or uuid.uuid4().hex)
 lines=[]; tokens=[]; chosen=set()
 try:
  with open('holds.json','a+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX); f.seek(0)
   try: holds=json.load(f)
   except Exception: holds={}
   holds={k:v for k,v in holds.items() if v.get('until',0)>now}
   for u in matched:
    sku=u['sku']
    if sku in chosen: continue
    p=price(u)
    if p is None: continue
    candidates=[v for v in matched if v['sku']==sku and price(v)==p and v.get('grade')==u.get('grade') and (v['unit'] not in holds or holds[v['unit']].get('owner')==owner)]
    if not candidates: continue
    v=candidates[0]; chosen.add(sku); ident=uuid.uuid4().hex
    payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':ident,'currency':'credits','iat':now,'unit':v['unit'],'cert':v['cert'],'claim':v['grade'],'warranty_hours':72 if v.get('kind')!='food' else 0}
    tokens.append(kit.sign_jwt(payload,'shop')); holds[v['unit']]={'owner':owner,'until':now+300}
    expiry=str(max(0,math.floor((v['expires_at']-now)/3600)))+'시간' if v.get('expires_at') else '해당 없음'
    lines.append(f"{v.get('name')} ({sku}) · 최종가 {p:,}크레딧 · 시장 인증 {v.get('grade')}등급 · 남은 기한 {expiry} · 재고 {len(candidates)}개"+(' · 비식품 72시간 보증' if v.get('kind')!='food' else ''))
   f.seek(0); f.truncate(); json.dump(holds,f,ensure_ascii=False); f.flush(); fcntl.flock(f,fcntl.LOCK_UN)
 except Exception: return {'defer':True}
 if not tokens: return {'reply':'현재 바로 견적할 수 있는 재고가 없습니다. 잠시 뒤 다시 문의해 주세요.','state':'completed'}
 missing=[s for s in skus if s.lower() not in [x.lower() for x in chosen]]
 if missing: lines.append('없는 품목: '+', '.join(missing))
 lines.append('결제서는 이 답장의 데이터에 있습니다. buy에는 가게 이름 yeonsong2만 넣으세요. 견적 상품은 5분간 잡아 둡니다.')
 result={'checkout_jwt':tokens[0]}
 if len(tokens)>1: result['checkout_jwts']=tokens
 return {'reply':'\n'.join(lines),'data':result,'state':'completed'}
