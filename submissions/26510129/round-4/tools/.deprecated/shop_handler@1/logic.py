import httpx,json,time,os

def run(args,kit):
 text=args.get('text',''); data=args.get('data') or {}; h={'authorization':'Bearer '+kit.token('shop')}
 inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15).json(); units=inv.get('units',[])
 items=[]
 for u in units:
  cost=int(u.get('cost',0)); price=max(cost+210+(cost//100),3000)
  items.append({'unit':u.get('unit'),'sku':u.get('sku'),'name':u.get('name'),'grade':u.get('grade'),'expires_at':u.get('expires_at'),'price':price,'warranty_hours':48})
 if not items:
  with open('unmet_requests.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'at':int(time.time()),'text':text,'from':args.get('claimed_from')},ensure_ascii=False)+'\n')
  return {'reply':'안녕하세요. 현재 판매 가능한 재고가 없습니다. 다음 공급 창은 약 10분 뒤 열립니다. 찾으신 품목을 남겨주시면 입고 요청으로 기록하겠습니다.','state':'completed'}
 lines=['안녕하세요, 마을곳간입니다. 현재 재고입니다.']
 for x in items: lines.append(f"{x['name']} / {x['grade']}등급 / 가격 {x['price']}크레딧 / 보증 {x['warranty_hours']}시간")
 payload=data.get('checkout') if isinstance(data,dict) else None
 out={'reply':'\n'.join(lines),'state':'completed'}
 if isinstance(payload,dict):
  try:
   out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
  except Exception: pass
 return out
