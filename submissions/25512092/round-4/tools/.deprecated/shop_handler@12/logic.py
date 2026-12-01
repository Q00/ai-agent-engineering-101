import json,re,time,math,uuid,httpx

def run(a,k):
 sf='test_state.json' if k.testing else 'handler_state.json'; lf='test_ledger.jsonl' if k.testing else 'ledger.jsonl'; t=a.get('text',''); ctx=a.get('context_id') or a.get('task_id') or 'x'; now=int(time.time())
 if len(t)>500 or any(x in t for x in ['대량','많이','특별히']): return {'defer':True}
 try:s=json.load(open(sf))
 except:s={}
 s={x:v for x,v in s.items() if isinstance(v,dict) and v.get('until',0)>now}
 def inv(): return httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10).json().get('units',[])
 try: units=inv()
 except: return {'defer':True}
 q=re.sub(r'(국내산|국산|\d+(?:\.\d+)?\s*(?:g|kg|개|봉)?|원)','',t.lower())
 def nm(u): return (u.get('name','')+' '+u.get('category','')).lower()
 if '쌀' in q: c=[u for u in units if any(x in nm(u) for x in ['쌀','백미','현미','즉석밥','햇반'])] or [u for u in units if any(x in nm(u) for x in ['떡','과자'])]
 else: c=[u for u in units if any(x in q and x in nm(u) for x in ['커피','원두','드립백','믹스','떡','과자','라면','생수','차','김치','두부','계란','식용유','통조림','양념'])]
 if not c:return {'defer':True}
 old=s.get(ctx); u=next((z for z in c if not any(v.get('unit')==z.get('unit') and x!=ctx for x,v in s.items())),c[0]); floor=math.ceil((float(u.get('cost',0))*1.1+210)/.99); lp=int(u.get('list_price',floor)); grade=u.get('grade',''); base=floor if grade=='C' else max(floor,lp); step=old.get('step',0) if old else 0
 accept=bool(old) and any(x in t for x in ['살게요','살래요','그걸로 할게요']) and not any(x in t for x in ['보류','말고','안 살','생각해','다음에','결제','구매','주문','주세요'])
 if old and not accept and any(x in t for x in ['흥정','깎','싸게']): step=min(step+1,2)
 price=max(floor, base if step==0 else (math.floor(base*.9) if step==1 else math.floor(base*.8)))
 msg=f"{u.get('name')} (등급 {grade}, {price:,}크레딧)"
 if not accept:
  s[ctx]={'unit':u.get('unit'),'price':price,'step':step,'until':now+600}; json.dump(s,open(sf,'w')); open(lf,'a').write(json.dumps({'customer':a.get('claimed_from',''),'message':t,'sku':u.get('sku'),'final_price':price,'sold':False,'result':'inquiry','kind':'inquiry'},ensure_ascii=False)+'\n'); return {'reply':msg+'입니다. 구매하시려면 “살게요”라고 말씀해 주세요.','state':'input_required'}
 try: fresh=inv(); u=next(z for z in fresh if z.get('unit')==u.get('unit'))
 except: return {'reply':'죄송합니다. 방금 재고가 소진되었습니다.','state':'rejected'}
 p={'id':str(uuid.uuid4()),'shop':'choo-chu','shop_url':k.shop_url,'item':u['sku'],'price':int(price),'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'claim':u.get('grade','')}; jwt=k.sign_jwt(p,'shop'); s[ctx]={'unit':u['unit'],'price':price,'until':now+600,'issued':True}; json.dump(s,open(sf,'w')); open(lf,'a').write(json.dumps({'customer':a.get('claimed_from',''),'message':t,'sku':u['sku'],'final_price':price,'sold':False,'result':'checkout_issued','kind':'deal'},ensure_ascii=False)+'\n'); return {'reply':msg+' 결제용 서명 영수증을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}