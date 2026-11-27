import httpx,json,time,os,re

def load(path,default):
    try:
        with open(path,encoding='utf-8') as f:return json.load(f)
    except Exception:return default

def run(args,kit):
    text=str(args.get('text','')).strip(); now=int(time.time())
    headers={'authorization':'Bearer '+kit.token('shop')}
    try: inv=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=15).json()
    except Exception: inv={'units':[]}
    units=inv.get('units',[]) or []; policy=load('policy.json',{})
    res=load('reservations.json',{}); res={k:v for k,v in res.items() if int(v.get('until',0))>now}
    avail=[u for u in units if str(u.get('unit')) not in res]
    words=[w for w in re.split(r'[^0-9a-zA-Z가-힣]+',text.lower()) if len(w)>=2]
    def hit(u):
        s=' '.join(str(u.get(k,'')) for k in ('sku','name','category')).lower()
        return any(w in s for w in words)
    matched=[]
    for u in avail:
        if hit(u) and not any(x.get('sku')==u.get('sku') for x in matched):matched.append(u)
    if not matched:
        with open('unmet_requests.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'at':now,'text':text,'from':args.get('claimed_from')},ensure_ascii=False)+'\n')
        msg='찾으신 품목은 현재 재고가 없습니다. 없는 상품은 없다고 안내드립니다. 다음 공급 창에 입고를 확인하겠습니다.'
        return {'reply':msg,'state':'completed'}
    lines=['안녕하세요, 마을곳간입니다. 요청하신 상품입니다.']; jw=[]
    for u in matched:
        sku=str(u.get('sku','')); cost=int(u.get('cost',0) or 0); grade=str(u.get('grade','A')).upper()
        p=policy.get(sku, u.get('list_price',0))
        try:p=int(p)
        except:p=0
        floor=cost+210+(cost//100)
        discount={'B':0.95,'C':0.90}.get(grade,1.0)
        price=max(floor,int(p*discount)) if p else int(floor*1.1)
        exp=u.get('expires_at'); left=u.get('hours_left')
        if exp:
            try:left=max(0,round((float(exp)-now)/3600,1))
            except:pass
        if left is None:left='미상'
        unit=str(u.get('unit')); res[unit]={'until':now+600,'task':args.get('task_id'),'claimed_from':args.get('claimed_from')}
        payload={'id':args.get('task_id') or 'checkout-'+unit+'-'+str(now),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id'),'currency':'credits','iat':now,'unit':unit,'claim':grade,'warranty_hours':48}
        jw.append(kit.sign_jwt(payload,'shop'))
        lines.append(f"{u.get('name',sku)} / {grade}등급 / 남은 {left}시간 / {price}크레딧 / 보증 48시간")
    with open('reservations.json','w',encoding='utf-8') as f:json.dump(res,f,ensure_ascii=False)
    data={'checkout_jwts':jw}
    if len(jw)==1:data['checkout_jwt']=jw[0]
    return {'reply':'\n'.join(lines)+'\n결제하실 상품을 확인해 주세요.','data':data,'state':'completed'}
