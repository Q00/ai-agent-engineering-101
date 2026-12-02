import httpx,time,datetime

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status()
 now=time.time(); units=[u for u in r.json().get('units',[]) if not u.get('expires_at') or u['expires_at']>now+300]
 if args.get('sku'): units=[u for u in units if u['sku']==args['sku']]
 if not units: return {'error':'no suitable inventory'}
 u=units[0]; price=args.get('price',u['list_price'])
 if not isinstance(price,int) or isinstance(price,bool) or price<1: return {'error':'invalid price'}
 expiry=('유통기한 '+datetime.datetime.fromtimestamp(u['expires_at'],datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')+' (임박 여부를 확인해 주세요). ' if u.get('expires_at') else '')
 text=f"안녕하세요, thisjonghoon 가게입니다. {u['name']} 1개, SKU {u['sku']}, 현재 재고 등급 {u['grade']}, 가격 {price}원입니다. {expiry}실물 상태는 별도 확인하지 않았습니다. 구매 전 재고와 가격을 문의해 주세요. https://a2a-r4.jghn.dev/.well-known/agent-card.json"
 if kit.testing: return {'text':text}
 p=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=20); return {'status':p.status_code,'body':p.text,'text':text}
