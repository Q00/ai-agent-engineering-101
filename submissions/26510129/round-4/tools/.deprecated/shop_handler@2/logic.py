import httpx,json,time,os,re

def _load(path, default):
    try:
        with open(path,encoding='utf-8') as f: return json.load(f)
    except Exception: return default

def run(args,kit):
    text=str(args.get('text','')).strip()
    headers={'authorization':'Bearer '+kit.token('shop')}
    try:
        inv=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=15).json()
    except Exception:
        inv={'units':[]}
    units=inv.get('units',[]) or []
    now=int(time.time())
    reservations=_load('reservations.json',{})
    reservations={k:v for k,v in reservations.items() if int(v.get('until',0))>now}
    available=[u for u in units if str(u.get('unit')) not in reservations]
    def wanted(u):
        vals=[u.get('sku',''),u.get('name',''),u.get('category','')]
        s=' '.join(str(v) for v in vals if v).lower()
        words=[w for w in re.split(r'[^0-9a-zA-Z가-힣]+',text.lower()) if len(w)>=2]
        return any(w in s for w in words)
    matched=[]
    for u in available:
        if wanted(u) and not any(x.get('sku')==u.get('sku') for x in matched): matched.append(u)
    if not matched and not available:
        msg='안녕하세요. 현재 판매 가능한 재고가 없습니다. 다음 공급 창을 확인해 입고하겠습니다.'
        with open('unmet_requests.jsonl','a',encoding='utf-8') as f: f.write(json.dumps({'at':now,'text':text,'from':args.get('claimed_from')},ensure_ascii=False)+'\n')
        return {'reply':msg,'state':'completed'}
    if not matched:
        with open('unmet_requests.jsonl','a',encoding='utf-8') as f: f.write(json.dumps({'at':now,'text':text,'from':args.get('claimed_from')},ensure_ascii=False)+'\n')
        return {'reply':'찾으신 품목은 현재 재고가 없습니다. 없는 상품은 없다고 안내드리며 다음 공급 창에 입고를 확인하겠습니다. 현재 판매 가능 상품을 원하시면 말씀해 주세요.','state':'completed'}
    jwts=[]; lines=['안녕하세요, 마을곳간입니다. 요청하신 상품입니다.']
    for u in matched:
        cost=int(u.get('cost',0) or 0)
        base=u.get('recent_median',u.get('median_price',u.get('list_price',0)))
        try: base=int(base or 0)
        except: base=0
        target=max(cost+210+(cost//100), int(base*0.65) if base else 0)
        price=max(target, int((cost+210+(cost//100))*1.10))
        unit=str(u.get('unit'))
        reservations[unit]={'until':now+600,'task':args.get('task_id'),'claimed_from':args.get('claimed_from')}
        payload={'id':args.get('task_id') or ('checkout-'+unit+'-'+str(now)),'shop':kit.name,'shop_url':kit.shop_url,'item':u.get('sku'),'price':price,'task':args.get('task_id'),'currency':'credits','iat':now,'unit':unit,'claim':u.get('grade'),'warranty_hours':48}
        jwts.append(kit.sign_jwt(payload,'shop'))
        left=u.get('hours_left',u.get('shelf_hours','미상'))
        lines.append(f"{u.get('name',u.get('sku'))} / {u.get('grade','현재')}등급 / 남은 {left}시간 / {price}크레딧 / 보증 48시간")
    with open('reservations.json','w',encoding='utf-8') as f: json.dump(reservations,f,ensure_ascii=False)
    out={'reply':'\n'.join(lines)+'\n결제하실 상품을 확인해 주세요.','data':{'checkout_jwts':jwts},'state':'completed'}
    if len(jwts)==1: out['data']['checkout_jwt']=jwts[0]
    return out
