import httpx,time,re

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status();d=r.json();us=d.get('inventory',d if isinstance(d,list) else [])
 if isinstance(us,dict):us=[dict(v,sku=k) for k,v in us.items()]
 g={}
 for u in us:
  if isinstance(u,dict) and u.get('sku'):g.setdefault(u['sku'],[]).append(u)
 t=str(args.get('text',''));m=[]
 for sku,x in g.items():
  u=x[0];s=str(u.get('name',''))+' '+str(u.get('category',''))
  if sku in t or any(w in t for w in re.findall(r'[가-힣]{2,}',s)):m.append((sku,x))
 if not m:
  return {'reply':'현재 보유 카테고리: '+', '.join(dict.fromkeys(str(x[0].get('category','')) for x in g.values()))+'.','state':'completed'}
 sku,x=m[0];x=sorted(x,key=lambda u:{'new':0,'A':1,'B':2,'C':3}.get(str(u.get('grade','')),9));u=x[0];lp=int(u.get('list_price',u.get('price',0)));p=max(300,lp*60//100);name=u.get('name',sku);gr=u.get('grade','미기재');base={'reply':f'마감 정리 세일입니다. {name} {len(x)}개 보유, 현재 등급 {gr}, 마감가 {p} credits입니다(정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'}
 if re.search(r'구매|결제|checkout|살게|동의|진행',t,re.I):
  q={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('unit_id',u.get('id'))),'cert':u.get('cert'),'claim':gr,'warranty_hours':72,'private':True};base['data']={'checkout_jwt':kit.sign_jwt(q,'shop')};base['state']='completed'
 else:base['reply']+=' 결제·구매 동의 시 말씀해 주세요.';base['state']='input_required'
 return base