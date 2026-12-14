import httpx,re,time,uuid,math

def run(args,kit):
 text=str(args.get('text',''))
 if re.search(r'할인|깎|흥정|네고|얼마까지|가격\s*조정|어떻게|왜|궁금|문의|\?',text,re.I): return {'defer':True}
 if not re.search(r'구매|주문|살게|살래|사겠습니다|사고\s*싶|결제|사\s*주세요|사려|구입|buy|order|purchase|checkout',text,re.I): return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json().get('data',r.json()).get('units',[])
 except Exception:return {'defer':True}
 now=int(time.time());matches=[]
 for u in units:
  if u.get('expires_at') and u['expires_at']<=now: continue
  name=str(u.get('name',''));sku=str(u.get('sku',''))
  words=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',name) if len(w)>1 and not w.isdigit()]
  if (sku and sku.lower() in text.lower()) or any(w.lower() in text.lower() for w in words):matches.append(u)
 if len({u.get('sku') for u in matches})!=1:return {'defer':True}
 u=min(matches,key=lambda x:(x.get('expires_at') or 9999999999,x.get('cost',0)))
 remainder=text.replace(str(u.get('name','')),'')
 if re.search(r'([2-9]|[1-9][0-9]+|두|세|네|다섯|여섯|둘|셋)\s*(개|병|세트|박스|팩|묶음)',remainder): return {'defer':True}
 prices={'u-558607c1ed2f':3410,'u-d476e6e07a4c':6077,'u-eac1fe85a7c2':5324,'u-1051042e76bb':3639,'u-15f37890d1ce':6643,'u-3856e05779fb':3552,'u-63139db16cec':2361,'u-a272ed05734c':17058,'u-847a294c485c':2110,'u-3e0518ec2651':2671,'u-94fa790bea04':8984,'u-1735716cdaf1':4993,'u-0cffffb7cd61':2494,'u-9c2faa920537':4094,'u-472779a5e39a':702,'u-5cfdb387701c':5733,'u-d068a5a2aebc6':3175,'u-d5349ec17c5d':7132}
 price=prices.get(u.get('unit'),math.ceil(int(u['cost'])*1.15))
 if price<int(u['cost']):return {'defer':True}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade']}
 jwt=kit.sign_jwt(p,'shop')
 expiry=(' 소비기한 시각은 '+str(u['expires_at'])+'입니다.') if u.get('expires_at') else ''
 return {'reply':f"{u['name']} 1개, 현재 {u['grade']}등급, {price}크레딧입니다."+expiry+' 서명된 결제서를 보내드립니다.','data':{'checkout_jwt':jwt},'state':'completed'}