import httpx,json,time,uuid,hashlib,re

def run(args,kit):
 t=args.get('text',''); start=time.time(); sku=args.get('sku') or ('G0176d541' if 'G0176d541' in t else None); grade=args.get('grade') or ('B' if sku=='G0176d541' else None); p=args.get('price')
 if p is None:
  n=re.findall(r'[0-9][0-9,]{2,}',t); p=int(n[-1].replace(',','')) if n else None
 intent=any(x in t for x in ('구매','주문','결제','사고 싶')); confirm=args.get('confirm') or any(x in t for x in ('구매 확정','결제 확정','주문 확정'))
 if not(sku and grade in 'ABC' and p and int(args.get('qty',1))==1 and intent): return {'defer':True}
 if not confirm:return {'reply':f'{sku} {grade}등급 1개, {p:,} 크레딧 조건을 확인했습니다. 구매 확정을 명시해 주세요.','state':'input_required'}
 if kit.testing:return {'error':'test mode: issuance disabled','state':'rejected'}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); inv=r.json()
 try:
  with open('offers.json') as f:o=json.load(f)
 except FileNotFoundError:o={}
 now=int(time.time()); us=[u for u in inv.get('units',[]) if u.get('sku')==sku and u.get('grade')==grade and u.get('unit') not in o and (not u.get('expires_at') or u['expires_at']>now+3600)]
 if not us:return {'error':'no matching unreserved stock','state':'rejected'}
 u=min(us,key=lambda x:int(x.get('cost',0))); net=p-p//100-210-int(u.get('cost',0)); ident=str(uuid.uuid4()); payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':ident,'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':grade,'warranty_hours':0}; jwt=kit.sign_jwt(payload,'shop'); o[u['unit']]=now
 with open('offers.json','w') as f:json.dump(o,f)
 return {'checkout_jwt':jwt,'payload':payload,'jwt_sha256':hashlib.sha256(jwt.encode()).hexdigest(),'signature_present':True,'unit':u['unit'],'net_before_storage':net,'response_ms':round((time.time()-start)*1000,2),'state':'completed'}
