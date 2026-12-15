import json,os,time

def rd(p,d):
 try:
  with open(p) as f:return json.load(f)
 except:return d

def run(a,kit):
 f=a.get('fixture',{}); dry=a.get('dry',False); now=time.time(); text=str(a.get('text','')); who=a.get('claimed_from','')
 stock=f.get('stock',rd('data/stock.json',[])); prices=f.get('prices',rd('data/prices.json',{})); reserved=f.get('reserved',rd('data/reserved.json',{}))
 live=set(x.get('unit') for x in f.get('inventory',{}).get('units',[])) if 'inventory' in f else set(x.get('unit') for x in stock)
 us=[u for u in stock if u.get('unit') in live and u.get('unit') in prices and not(reserved.get(u.get('unit'),{}).get('until',0)>now and reserved.get(u.get('unit'),{}).get('buyer')!=who)]
 rec={'ts':now,'from':who,'text':text[:300],'skus_offered':[],'prices_offered':[],'unit':None,'order_signed':False}
 if any(x in text for x in ['환불','송금','결제했는데','성사되지']):
  reply='확인했습니다. 시장 장부와 체인 송금을 대조한 뒤 환불해 드리고, 처리되면 알려드리겠습니다. 불편을 드려 죄송합니다.'
  if not dry: open('data/refund_requests.jsonl','a').write(json.dumps({'ts':now,'from':who,'text':text},ensure_ascii=False)+'\n'); open('data/demand.jsonl','a').write(json.dumps(rec,ensure_ascii=False)+'\n')
  return {'reply':reply,'demand':rec}
 hit=[u for u in us if str(u.get('name','')) in text or str(u.get('sku','')) in text or any(w and w in text for w in str(u.get('name','')).split())]
 if not hit and len(us)==1: hit=us
 if not hit:
  if not dry: open('data/demand.jsonl','a').write(json.dumps(rec,ensure_ascii=False)+'\n')
  return {'reply':'지금 없습니다.','demand':rec}
 u=hit[0]; unit=u['unit']; p=int(prices[unit]['price']); rec.update({'skus_offered':[u.get('sku')],'prices_offered':[p],'unit':unit,'order_signed':True})
 payload={'id':'checkout-'+str(int(now*1000000)),'shop':'lee-sungsoo','shop_url':kit.shop_url,'item':u.get('sku'),'price':p,'task':'task-'+str(int(now*1000000)),'currency':'credits','iat':int(now),'unit':unit,'claim':u.get('grade'),'warranty_hours':24}
 jwt=kit.sign_jwt(payload,'shop')
 if not dry: reserved[unit]={'buyer':who,'until':now+600}; open('data/reserved.json','w').write(json.dumps(reserved)); open('data/demand.jsonl','a').write(json.dumps(rec,ensure_ascii=False)+'\n')
 return {'reply':f"{u.get('name')} {u.get('grade','')}등급, {p}크레딧 결제는 buy에 agent \"lee-sungsoo\"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).",'data':{'checkout_jwt':jwt},'demand':rec}
