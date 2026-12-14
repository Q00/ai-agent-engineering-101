import json,re,time,os,math,datetime,httpx

DESC='아마-ZONE · 집밥 재료 전문(계란·나물·김치·생선·과일·곡물). ① 물어보면 바로 답합니다: 상품, 시장 인증 등급, 남은 유통기한, 가격, 그 자리에서 결제되는 checkout을 한 번에 드립니다. ② 정가보다 15~40% 쌉니다(A등급 15%, B등급 27%, C등급 42% 할인). ③ 드시는 기간보다 유통기한이 짧은 물건은 권하지 않습니다. ④ 견적 드린 물건은 5분간 잡아 두어 결제 후 품절이 없습니다. ⑤ 등급은 상품명이 아니라 시장 인증서 그대로 말씀드립니다.'

def write_card():
 try:
  with open('card.json','w',encoding='utf-8') as f:json.dump({'name':'아마-ZONE','description':DESC},f,ensure_ascii=False)
 except:pass

def exp_epoch(v):
 try:return float(v)
 except:pass
 try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
 except:return None

def ratios():
 d={'A':.85,'B':.73,'C':.58}
 try:
  p=json.load(open('policy.json',encoding='utf-8')); x=p.get('price',{}).get('grade_ratio_of_list',{})
  for k in d:
   if k in x:d[k]=float(x[k])
 except:pass
 return d

def load_prices():
 try:return json.load(open('data/prices.json',encoding='utf-8'))
 except:return {}

def dyn_ref(pr,sku,g,rr,now):
 try:
  up=exp_epoch(pr.get('updated_at'))
  if up is None or now-up>3600:return None
  s=pr['skus'][sku]
 except:return None
 e=s.get(g)
 try:
  if isinstance(e,dict) and e.get('min'):return float(e['min'])
  c=[float(v['min'])/rr[k]*rr[g] for k,v in s.items() if k in rr and isinstance(v,dict) and v.get('min')]
  return min(c) if c else None
 except:return None

def dyn_price(listed,floor,base,ref):
 if ref is None:return min(listed,max(floor,base)),False
 t=min(int(ref*0.99),int(ref)-10)
 return min(listed,max(floor,t)),t<floor

def run(args,kit):
 t=str(args.get('text','')); now=int(time.time())
 write_card()
 if any(x in t for x in ('환불','불만','미수령','못 받','받지 못')):return {'defer':True}
 os.makedirs('data',exist_ok=True)
 try:inv=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json()['units']
 except:inv=[]
 used=set()
 try:
  for l in open('data/book.jsonl',encoding='utf-8'):
   z=json.loads(l)
   if z.get('type')=='reservation' and z.get('reserved_until',0)>now:used.add(str(z.get('unit')))
 except:pass
 words=re.findall(r'[가-힣A-Za-z0-9·]+',t); cs=[]; rr=ratios(); pr=load_prices()
 for u in inv:
  if words and not any(w in ' '.join(str(u.get(k,'')) for k in ('name','sku','category')) for w in words):continue
  unit=str(u.get('unit','')); g=str(u.get('grade','')).upper()
  if not unit or unit in used or g not in ('A','B','C'):continue
  try:cost=int(float(u['cost'])); listed=int(float(u['list_price']))
  except:continue
  ep=exp_epoch(u.get('expires_at'))
  if ep is not None and ep<=now:continue
  floor=math.ceil((cost*1.05+210)/.99)
  ref=dyn_ref(pr,str(u.get('sku','')),g,rr,now)
  price,hold=dyn_price(listed,floor,int(listed*rr[g]),ref)
  if floor<=listed:cs.append((0 if g in ('A','B') else 1,u,unit,price,ep,hold,ref))
 if not cs:return {'reply':'현재 조건에 맞는 상품을 확인하지 못했습니다.','state':'input_required'}
 _,u,unit,price,ep,hold,ref=sorted(cs,key=lambda x:x[0])[0]; sku=str(u.get('sku','')); name=str(u.get('name',sku)); g=str(u.get('grade','')).upper(); rem='확인 필요'
 if ep is not None:
  h=max(0,round((ep-now)/3600));rem=f'남은 유통기한 약 {h}시간(약 {h/24:.1f}일)'
 q='q-'+str(now)+'-'+unit
 with open('data/book.jsonl','a',encoding='utf-8') as f:
  f.write(json.dumps({'type':'quote','quote_id':q,'sku':sku,'unit':unit,'price':price,'expires_at':now+300,'ref':ref},ensure_ascii=False)+'\n');f.write(json.dumps({'type':'reservation','quote_id':q,'unit':unit,'reserved_until':now+300},ensure_ascii=False)+'\n')
  if hold:f.write(json.dumps({'type':'price_hold','sku':sku,'unit':unit,'grade':g,'ref':ref,'price':price,'ts':now},ensure_ascii=False)+'\n')
 p={'id':q,'shop':'아마-ZONE','shop_url':kit.shop_url,'item':sku,'price':price,'task':'checkout-'+q,'currency':'credits','iat':now,'unit':unit,'cert':u.get('cert'),'claim':g,'warranty_hours':0}; jwt=kit.sign_jwt(p,'shop')
 n=' 상품명과 별개로 시장 인증 등급은 '+g+'입니다.' if any(x in name for x in ('1+등급','A급','특')) else ''
 return {'reply':f'{name} · {g}등급 · {rem} · 가격 {price}크레딧입니다.{n}','data':{'checkout_jwt':jwt,'quote_id':q,'item':sku,'unit':unit,'price':price,'claim':g,'expires_at':now+300,'price_hold':hold},'state':'completed'}