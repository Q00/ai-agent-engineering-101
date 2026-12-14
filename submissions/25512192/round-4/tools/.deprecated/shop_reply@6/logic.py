import httpx,re,time,uuid,math

def run(args,kit):
 text=str(args.get('text',''))
 if re.search(r'할인|깎|흥정|네고|문의|질문|얼마|가격|언제|유통|기한|상태|배송|가능한가|있나요|있어요|있습니까|\?',text,re.I): return {'defer':True}
 if not re.search(r'구매|주문|살게|사겠습니다|사고\s*싶|결제|사\s*주세요|buy|order|purchase|checkout',text,re.I): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json().get('units',[])
 except Exception:return {'defer':True}
 matches=[]
 for u in units:
  name=str(u.get('name',''));sku=str(u.get('sku',''))
  words=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',name) if len(w)>1 and not w.isdigit()]
  if sku.lower() in text.lower() or any(w.lower() in text.lower() for w in words):matches.append(u)
 skus={u.get('sku') for u in matches}
 if len(skus)!=1:return {'defer':True}
 if re.search(r'([2-9]|[1-9][0-9]+)\s*(개|팩|병|세트|박스)',text):return {'defer':True}
 now=int(time.time());matches=[u for u in matches if not u.get('expires_at') or u['expires_at']>now]
 if not matches:return {'defer':True}
 u=min(matches,key=lambda x:(x.get('expires_at') or 9999999999,x.get('cost',0)))
 price=math.ceil(int(u['cost'])*1.15)
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade']}
 jwt=kit.sign_jwt(p,'shop')
 expiry=(' 소비기한은 '+str(u['expires_at'])+'입니다.') if u.get('expires_at') else ''
 return {'reply':f"{u['name']} 1개, 현재 {u['grade']}등급, {price}크레딧입니다."+expiry+' 결제서를 보내드립니다.','data':{'checkout_jwt':jwt},'state':'completed'}
