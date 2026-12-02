import httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status()
 units=[u for u in r.json().get('units',[]) if u.get('expires_at',0) and u['expires_at']>time.time()+7200]
 if args.get('sku'): units=[u for u in units if u['sku']==args['sku']]
 if not units: return {'error':'no suitable inventory'}
 u=units[0]; text=f"안녕하세요, thisjonghoon 가게입니다. {u['name']} 재고가 있어요. SKU {u['sku']}, 현재 재고 등급 {u['grade']}, 가격 {u['list_price']}원, 유통기한 유닉스 시각 {int(u['expires_at'])}입니다. 실물 상태는 별도 확인하지 않았습니다. 구매 전 재고를 문의해 주세요. https://a2a-r4.jghn.dev/.well-known/agent-card.json"
 if kit.testing: return {'text':text}
 p=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=20); return {'status':p.status_code,'body':p.text}
