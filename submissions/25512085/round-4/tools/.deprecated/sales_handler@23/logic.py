import os,json,time,re
from urllib.request import Request,urlopen
BOOK='reserved_units.json'
R={'A':3,'B':2,'C':1}
def _id(u): return str(u.get('unit',u.get('id','')))
def _load():
 try:
  with open(BOOK,encoding='utf-8') as f:
   x=json.load(f); return x if isinstance(x,dict) else {}
 except Exception: return {}
def _save(x):
 with open(BOOK+'.tmp','w',encoding='utf-8') as f:
  json.dump(x,f,ensure_ascii=False,separators=(',',':')); f.flush(); os.fsync(f.fileno())
 os.replace(BOOK+'.tmp',BOOK)
def _clean(book,now):
 for k,v in list(book.items()):
  if isinstance(v,dict) and v.get('status','pending')=='pending' and float(v.get('until',0) or 0)<=now: del book[k]
def _units(kit,data):
 if kit.testing: return data.get('_units',[])
 req=Request(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
 with urlopen(req,timeout=5) as r: raw=json.loads(r.read().decode('utf-8'))
 return raw.get('units',raw if isinstance(raw,list) else [])
def run(args,kit):
 data=args.get('data') if isinstance(args.get('data'),dict) else {}
 text=str(args.get('text','') or '')
 full=text+' '+' '.join(str(x) for x in (args.get('history') or []))
 if any(x in text for x in ('추천','비교','환불','불량','파손','흥정')): return {'defer':True}
 try: qty=int(data.get('qty',1))
 except Exception: return {'reply':'주문 수량을 숫자로 알려 주세요.','state':'input_required'}
 if qty!=1: return {'reply':'결제서는 인증 실물 1개씩 발행합니다.','state':'input_required'}
 msku=re.search(r'\bG[0-9A-Za-z]+\b',full); muid=re.search(r'\bu-[0-9A-Za-z]+\b',full)
 sku=str(data.get('sku') or (msku.group(0) if msku else '')); uid=str(data.get('unit') or (muid.group(0) if muid else '')); task=str(args.get('task_id','') or '')
 try: units=_units(kit,data)
 except Exception: return {'reply':'공식 재고를 확인 중입니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
 now=time.time(); book=data.get('_test_book') if kit.testing and isinstance(data.get('_test_book'),dict) else _load(); _clean(book,now)
 old=next((v for v in book.values() if isinstance(v,dict) and task and v.get('task_id')==task),None)
 if old and old.get('status')!='pending': return {'reply':'기존 주문의 정산 상태를 확인 중입니다.','state':'input_required'}
 if old and float(old.get('until',0))>now: return {'reply':'기존 결제 견적입니다.','data':{'checkout_jwt':old['checkout_jwt'],'unit':old['unit'],'sku':old['sku'],'price':old['price'],'total_price':old['price'],'grade':old['grade'],'expires_at':old.get('expires_at')},'state':'completed'}
 held={str(v.get('unit')) for v in book.values() if isinstance(v,dict) and v.get('status')=='pending'}
 avail=[u for u in units if _id(u) and _id(u) not in held and not u.get('expired') and not u.get('is_expired')]
 cand=[u for u in avail if (not uid or _id(u)==uid) and (not sku or str(u.get('sku'))==sku)]
 if not sku and not uid:
  hit=next((w for w in ['두유','커피','김치','생수','차','요거트','계란','두부','청소기'] if w in full),''); cand=[u for u in avail if hit and hit in str(u.get('name',''))]
 if not cand: return {'defer':True}
 u=sorted(cand,key=lambda z:float(z.get('expires_at',9999999999) or 9999999999))[0]
 if str(u.get('kind','food'))!='food' and 'price' not in data: return {'defer':True}
 grade=str(u.get('grade',''))
 if grade not in R: return {'reply':'인증 등급을 확인할 수 없어 판매를 보류합니다.','state':'input_required'}
 price=int(data.get('price',u.get('price',u.get('sale_price',0))) or 0)
 if price<=0: return {'reply':'공식 판매가를 확인 중입니다.','state':'input_required'}
 until=int(now)+120; payload={'shop':kit.address('shop'),'item':str(u.get('sku','')),'unit':_id(u),'price':price,'claim':grade,'until':until}; jwt=kit.sign_jwt(payload,'shop')
 book[task or ('order-'+_id(u))]={'task_id':task,'unit':_id(u),'sku':payload['item'],'price':price,'grade':grade,'until':until,'expires_at':u.get('expires_at'),'checkout_jwt':jwt,'status':'pending'}
 if not kit.testing: _save(book)
 return {'reply':str(u.get('name','상품'))+' 1개 결제 견적입니다.','data':{'checkout_jwt':jwt,'unit':_id(u),'sku':payload['item'],'price':price,'total_price':price,'grade':grade,'expires_at':u.get('expires_at')},'state':'completed'}
