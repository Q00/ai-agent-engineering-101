import json,re,math,time,statistics,httpx

def get(url,h):
 try:return httpx.get(url,headers=h,timeout=8).json()
 except:return {}
def flat(x):
 if isinstance(x,dict):
  for k in ('body','units','inventory','items','records','ledger','transactions','settles'):
   if k in x:return flat(x[k])
  return [x]
 return x if isinstance(x,list) else []
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; base=kit.market.rstrip('/'); text=str(args.get('text',''))
 with open('card.json','w',encoding='utf8') as f: json.dump({'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','장류','반찬','김치','곡물','계란','우유·두유','생수·커피','원예·청소·정리용품']},f,ensure_ascii=False)
 m=re.search(r'(?:예산|한도)\s*([\d,]+)\s*(만원|만|천원|천)?',text); budget=300000
 if m: budget=min(300000,int(m.group(1).replace(',',''))*{'만원':10000,'만':10000,'천원':1000,'천':1000}.get(m.group(2),1))
 stop=set('추천 상품 가격 얼마 주세요 사고 싶어요 구매 예산 한도 있는 있나요 팔아요 파나요 좀 요 원 매일 아이들 가족 오늘 바로 마셔 마실 거예요 예요'.split())
 terms=[x for x in re.findall(r'[가-힣A-Za-z0-9·]+',text) if x not in stop and len(x)>1 and not x.isdigit()]
 inv=flat(get(base+'/api/inventory',h)); label=lambda u:' '.join(str(u.get(k,'')) for k in ('name','product_name','item','category','sku'))
 matches=[u for u in inv if any(q in label(u) for q in terms)] if terms else []; pool=matches or inv
 food=any(x in text for x in '우유 두유 김치 반찬 나물 계란 곡물 빵 과일 채소 찌개 탕 장류 젓갈 생수'.split()); today=any(x in text for x in ('오늘','지금','바로')); daily=any(x in text for x in ('매일','아이들','가족','하루')); qm=re.search(r'(\d+)\s*(?:팩|개|병|봉|묶음|세트)',text); qty=int(qm.group(1)) if qm else 1; need=24 if today else qty*24 if daily else 24
 def life(u):
  try:return max(0,(float(u['expires_at'])-time.time())/3600)
  except:return -1
 def grade(u):return str(u.get('grade','')).upper()
 if food:
  ab=[u for u in pool if life(u)>=need and grade(u) in ('A','B')]
  if not ab and not today:return {'reply':'현재 요청에 맞는 충분한 유통기한의 A·B등급 단위가 없습니다. C등급은 권하지 않겠습니다.','state':'input_required'}
  pool=ab or [u for u in pool if grade(u)=='C'] or pool
 med={}
 for r in flat(get(base+'/api/ledger',h)):
  if isinstance(r,dict):
   try:med.setdefault(str(r.get('sku',r.get('item',r.get('product_sku')))),[]).append(float(r.get('amount',r.get('price',r.get('total')))))
   except:pass
 med={k:statistics.median(v) for k,v in med.items() if v}; out=[]
 for u in pool:
  try:c=int(float(u.get('cost',u.get('unit_cost',0)))); lp=int(float(u.get('list_price',u.get('price',0))))
  except:continue
  floor=c+math.ceil(c*.01)+210+max(1,math.ceil(c*.05)); sku=str(u.get('sku',u.get('item',u.get('id','')))); p=max(floor,math.floor(med.get(sku,lp*.65)))
  if 0<p<=budget:out.append((p,u))
 if not out:return {'reply':'요청하신 상품을 현재 권하기 어렵습니다.','state':'input_required'}
 p,u=min(out,key=lambda z:(0 if u_in(z[1],matches) else 1,0 if grade(z[1])=='A' else 1 if grade(z[1])=='B' else 2,z[0]))
 sku=u.get('sku',u.get('item',u.get('id'))); name=u.get('name',u.get('product_name','상품')); g=u.get('grade','등급 확인'); lh=round(life(u),1) if life(u)>=0 else '확인 필요'
 same=[x[0] for x in out if str(x[1].get('sku',x[1].get('item',x[1].get('id'))))==str(sku) and grade(x[1]) in ('A','B')]
 note=' 오늘 바로 드실 경우라 C등급임을 밝히고 할인한 가격입니다.' if today and grade(u)=='C' and same and p<min(same) else ''
 jwt=kit.sign_jwt({'shop':kit.shop_url,'item':sku,'price':int(p),'claim':g,'warranty_hours':0},'shop')
 return {'reply':f'추천 상품은 {name} · {g} · 남은 유통기한 {lh}시간 · {int(p)}크레딧입니다.{note} 바로 구매하실 수 있습니다.','data':{'checkout_jwt':jwt,'item':sku,'name':name,'price':int(p),'claim':g,'shelf_hours':lh,'warranty_hours':0},'state':'completed'}
def u_in(x,arr):
 return any(x is y for y in arr)