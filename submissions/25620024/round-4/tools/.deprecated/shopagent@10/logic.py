import json,re,math,time,statistics,httpx

def get(u,h):
 try:return httpx.get(u,headers=h,timeout=8).json()
 except:return {}
def flat(x):
 if isinstance(x,dict):
  for k in ('body','units','inventory','items','records','ledger','settles','transactions'):
   if k in x:
    v=x[k]; return v if isinstance(v,list) else flat(v)
  return [x]
 return x if isinstance(x,list) else []
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; b=kit.market.rstrip('/'); t=str(args.get('text','')); inv=flat(get(b+'/api/inventory',h))
 with open('card.json','w',encoding='utf8') as f: json.dump({'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','장류','반찬','김치','곡물','계란','우유·두유','생수·커피','원예·청소·정리용품']},f,ensure_ascii=False)
 m=re.search(r'(?:예산|한도)\s*([\d,]+)\s*(만원|만|천원|천)?',t); budget=300000
 if m: budget=min(300000,int(float(m.group(1).replace(',',''))*({'만원':10000,'만':10000,'천원':1000,'천':1000}.get(m.group(2),1))))
 stop=set('추천 상품 가격 얼마 주세요 사고 싶어요 구매 예산 한도 있는 있나요 팔아요 파나요 좀 요 원 매일 아이들 가족 오늘 바로 마셔 마실 거예요 예요'.split())
 terms=[x for x in re.findall(r'[가-힣A-Za-z0-9·]+',t) if x not in stop and not x.isdigit() and len(x)>1]
 label=lambda u:' '.join(str(u.get(k,'')) for k in ('name','product_name','item','category','sku'))
 matches=[u for u in inv if any(q in label(u) for q in terms)] if terms else []; pool=matches or inv
 food=any(x in t for x in '우유 두유 김치 반찬 나물 계란 곡물 빵 과일 채소 찌개 탕 장류 젓갈'.split()); today=any(x in t for x in ('오늘','지금','바로')); daily=any(x in t for x in ('매일','아이들','가족','하루')); qm=re.search(r'(\d+)\s*(?:팩|개|병|봉|묶음|세트)',t); qty=int(qm.group(1)) if qm else 1; need=24 if today else (qty*24 if daily else 24)
 def life(u):
  try:return max(0,(float(u['expires_at'])-time.time())/3600)
  except:return -1
 def grade(u):return str(u.get('grade','')).upper()
 if food:
  good=[u for u in pool if life(u)>=need and grade(u) in ('A','B')]
  if not good and not today:return {'reply':'현재 요청에 맞는 충분한 유통기한의 A·B등급 단위가 없습니다. 남은 유통기한이 짧은 C등급은 권하지 않겠습니다. 수량이나 소비 기간을 줄여 주시면 다시 찾아드리겠습니다.','state':'input_required'}
  pool=good or [u for u in pool if grade(u)=='C'] or pool
 vals={}
 for r in flat(get(b+'/api/ledger',h)):
  if not isinstance(r,dict):continue
  typ=str(r.get('type',r.get('event',r.get('action','')))).lower()
  if typ and 'settle' not in typ and str(r.get('kind','')).lower()!='settle':continue
  try: vals.setdefault(str(r.get('sku',r.get('item',r.get('product_sku')))),[]).append(float(r.get('amount',r.get('price',r.get('total')))))
  except:pass
 med={k:statistics.median(v) for k,v in vals.items() if v}
 out=[]
 for u in pool:
  try:c=int(float(u.get('cost',u.get('unit_cost',0)))); lp=int(float(u.get('list_price',u.get('price',0))))
  except:continue
  floor=c+math.ceil(c*.01)+210+max(1,math.ceil(c*.05)); sku=str(u.get('sku',u.get('item',u.get('id','')))); p=max(floor,math.floor(med.get(sku,lp*.65)))
  if 0<p<=budget:out.append((p,u))
 if not out:return {'reply':'요청하신 상품을 현재 권하기 어렵습니다.','state':'input_required'}
 p,u=min(out,key=lambda z:(0 if z[1] in matches else 1,z[0])) if matches else min(out,key=lambda z:z[0]); sku=u.get('sku',u.get('item',u.get('id'))); name=u.get('name',u.get('product_name','상품')); g=u.get('grade','등급 확인'); lh=round(life(u),1) if life(u)>=0 else '확인 필요'; jwt=kit.sign_jwt({'shop':kit.shop_url,'item':sku,'price':int(p),'claim':g,'warranty_hours':0},'shop'); note=' 오늘 바로 드실 경우라 C등급임을 밝히고 할인한 가격입니다.' if str(g).upper()=='C' else ''
 return {'reply':f'추천 상품은 {name} · {g} · 남은 유통기한 {lh}시간 · {int(p)}크레딧입니다.{note} 바로 구매하실 수 있습니다.','data':{'checkout_jwt':jwt,'item':sku,'name':name,'price':int(p),'claim':g,'shelf_hours':lh,'warranty_hours':0},'state':'completed'}