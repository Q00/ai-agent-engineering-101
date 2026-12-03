import datetime, json, re, time, uuid
import httpx
PRICES={'Gab7c8b3d':7490,'G159be1f8':2400}
KST=datetime.timezone(datetime.timedelta(hours=9))
STOP=set('문의 구매 있나요 있어요 주세요 상품 재고 안녕하세요 찾아요 찾습니다 원해요 필요해요 가능한가요 구할 혹시 저는 있을까요 살수 있는지 알려주세요 얼마인가요'.split())
def price(u): return PRICES.get(u['sku'],int(u['list_price']))
def expiry_text(ts,now):
 if not ts:return '해당 없음'
 d=datetime.datetime.fromtimestamp(ts,KST).strftime('%Y-%m-%d %H:%M KST')
 return f'{d} (약 {max(0,(ts-now)/3600):.1f}시간 남음)'
def keywords(text):
 out=[]
 for w in re.findall(r'[가-힣A-Za-z0-9]+',text):
  if w in STOP or len(w)<2:continue
  for s in ('이랑','하고','으로','에서','이나','라도','은','는','이','가','을','를','과','와','도'):
   if w.endswith(s) and len(w)-len(s)>=2:w=w[:-len(s)];break
  if w not in STOP:out.append(w)
 return out
def describe(u,now):return {'sku':u['sku'],'name':u['name'],'grade':u['grade'],'price':price(u),'expiry_kst':expiry_text(u.get('expires_at'),now)}
def run(args,kit):
 text=str(args.get('text') or '')
 if any(x in text.lower() for x in ('환불','고장','불량','refund','broken','complaint')):return {'defer':True}
 data=args.get('data') if isinstance(args.get('data'),dict) else {}; raw=text+' '+json.dumps(data,ensure_ascii=False)
 acceptable=data.get('acceptable') or data.get('skus') or []; acceptable=acceptable if isinstance(acceptable,list) else []
 sku=data.get('sku') or data.get('item'); h={'authorization':'Bearer '+kit.token('shop')}
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20);r.raise_for_status();now=time.time()
 units=[u for u in r.json().get('units',[]) if not u.get('expires_at') or u['expires_at']>now+3700];units.sort(key=lambda u:u.get('expires_at') or float('inf'))
 matches=[u for u in units if u['sku'] in acceptable or u['sku']==sku or u['sku'] in raw]
 if not matches and (sku or acceptable or re.search(r'\bG[0-9a-fA-F]{8}\b',raw)):return {'reply':'문의하신 SKU는 지금 판매 가능한 재고에서 찾지 못했어요.','state':'input_required'}
 if not matches:matches=[u for u in units if len(u.get('name',''))>=4 and u['name'] in raw]
 if not matches:
  words=keywords(text);items={}
  for u in units:
   if u['sku'] not in items and any(w in u.get('name','')+' '+u.get('category','') for w in words):items[u['sku']]=describe(u,now)
  if items:return {'reply':'관련 재고를 찾았어요. 원하시는 SKU를 알려주세요. 실물 상태는 별도로 확인하지 않았어요.','data':{'items':list(items.values())},'state':'input_required'}
  return {'reply':'지금 판매 가능한 재고에서 찾지 못했어요. 다른 이름으로도 찾아드릴게요.' if words else '어서 오세요. 찾으시는 상품명이나 SKU를 알려주세요.','state':'input_required'}
 for u in matches:
  p=price(u);payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
  if data.get('private') is True or '비공개' in text:payload['private']=True
  try: jwt=kit.sign_jwt(payload,'shop')
  except Exception: continue
  ex=expiry_text(u.get('expires_at'),now);return {'reply':f"{u['name']} {p:,}원입니다. 현재 재고 등급은 {u['grade']}이고 실물 상태는 별도로 확인하지 않았어요. 보증기간은 없습니다. 유통기한은 {ex}입니다. 재고는 1시간 보관해요. 이후 결제하셔서 재고가 없으면 환불해 드립니다.",'data':{'checkout_jwt':jwt,'sku':u['sku'],'price':p,'grade':u['grade'],'expires_at':u.get('expires_at')},'state':'completed'}
 return {'reply':'지금 해당 상품의 판매 가능한 재고를 잠시 보관하지 못했어요. 잠시 뒤 다시 시도해 주세요.','state':'input_required'}
