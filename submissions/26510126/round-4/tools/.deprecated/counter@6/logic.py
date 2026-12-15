import httpx,time,uuid,json,datetime,re

def expiry_text(ts,now):
 if not ts: return '해당 없음'
 dt=datetime.datetime.fromtimestamp(float(ts),datetime.timezone(datetime.timedelta(hours=9)))
 return dt.strftime('%Y-%m-%d %H:%M KST')+f' (약 {max(0,(float(ts)-now)/3600):.1f}시간 남음)'

def keywords(text):
 stop={'문의','구매','있나요','있어요','주세요','상품','재고','안녕하세요','찾아요','찾습니다','원해요','필요해요','가능한가요','구할','혹시','저는','있을까요','살수','있는지','알려주세요','얼마인가요','주세요'}
 out=[]
 for w in re.findall(r'[가-힣A-Za-z0-9]+',text):
  if w in stop or len(w)<2: continue
  for suffix in ('이랑','하고','으로','에서','이나','라도','은','는','이','가','을','를','과','와','도'):
   if w.endswith(suffix) and len(w)-len(suffix)>=2:
    w=w[:-len(suffix)]; break
  if w not in stop and len(w)>=2: out.append(w)
 return out

def run(args,kit):
 text=str(args.get('text') or '')
 if any(x in text.lower() for x in ['환불','고장','불량','refund','broken','complaint']): return {'defer':True}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); now=time.time(); units=[u for u in r.json().get('units',[]) if not u.get('expires_at') or u['expires_at']>now+3700]
 d=args.get('data') or {}; d=d if isinstance(d,dict) else {}; possible=d.get('acceptable') or d.get('skus') or []; possible=possible if isinstance(possible,list) else []; sku=d.get('sku') or d.get('item'); textall=text+' '+json.dumps(d,ensure_ascii=False)
 matches=[u for u in units if u['sku'] in possible or u['sku']==sku or u['sku'] in textall]
 requested=bool(sku or possible or re.search(r'\bG[0-9a-fA-F]{8}\b',textall))
 if not matches and requested: return {'reply':'문의하신 SKU는 현재 판매 가능한 재고에서 찾지 못했어요. 다른 상품도 찾아드릴까요?','state':'input_required'}
 if not matches: matches=[u for u in units if len(u.get('name',''))>=4 and u['name'] in textall]
 if not matches:
  words=keywords(text)
  partial=[u for u in units if any(w in (u.get('name','')+' '+u.get('category','')) for w in words)]
  if partial:
   seen=set(); items=[]
   for u in sorted(partial,key=lambda x:x.get('expires_at') or 99999999999):
    if u['sku'] in seen: continue
    seen.add(u['sku']); items.append({'sku':u['sku'],'name':u['name'],'grade':u['grade'],'price':u['list_price'],'expiry_kst':expiry_text(u.get('expires_at'),now)})
    if len(items)>=20: break
   return {'reply':'관련 재고를 찾아봤어요. 상품명과 용량을 확인하시고 원하시는 SKU를 알려주세요. 실물 상태는 별도 확인하지 않았습니다.','data':{'items':items},'state':'input_required'}
  if words: return {'reply':'말씀하신 이름으로는 현재 판매 가능한 재고를 찾지 못했어요. 다른 이름이나 원하시는 상품을 알려주시면 다시 찾아볼게요.','state':'input_required'}
  return {'reply':'어서 오세요. 찾으시는 상품명이나 SKU를 알려주세요.','state':'input_required'}
 u=sorted(matches,key=lambda x:x.get('expires_at') or 99999999999)[0]; price=int(u['list_price']); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
 if d.get('private') is True or '비공개' in text: payload['private']=True
 try: jwt=kit.sign_jwt(payload,'shop')
 except Exception: return {'reply':'죄송해요. 해당 재고가 예약 중이거나 방금 변경됐습니다. 다시 문의해 주세요.','state':'input_required'}
 return {'reply':f"{u['name']} {price}원입니다. 현재 재고 등급은 {u['grade']}이며 실물 상태는 별도 확인하지 않았어요. 보증기간은 없습니다. 유통기한: {expiry_text(u.get('expires_at'),now)}. 재고는 1시간 보관되며, 이후 늦게 결제하시면 재고가 없을 수 있어 환불해 드립니다.",'data':{'checkout_jwt':jwt,'sku':u['sku'],'price':price,'grade':u['grade'],'expires_at':u.get('expires_at')},'state':'completed'}