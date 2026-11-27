import httpx,json,time,os,re

PARTS=['에서는','으로는','이랑','하고','에서','으로','에는','이나','까지','부터','를','을','은','는','이','가','도','만','에','로','과','와','랑','의','좀','요']
GENERAL=['뭐','뭘','무엇','팔아','파는','재고','목록','메뉴','추천','있어요','있나요','전부','다','안녕','처음','구경','어떤','뭐가']
STOP=['안녕하세요','안녕','사고','싶어요','싶은데','주세요','있나요','있어요','있으면','지금','혹시','그리고','가격','얼마','얼마예요','하나','한개','마을곳간']

def load(path,default):
    try:
        with open(path,encoding='utf-8') as f:return json.load(f)
    except Exception:return default

def stem(w):
    for p in sorted(PARTS,key=len,reverse=True):
        if w.endswith(p) and len(w)-len(p)>=2:
            return w[:-len(p)]
    return w

def run(args,kit):
    text=str(args.get('text','')).strip(); now=int(time.time())
    headers={'authorization':'Bearer '+kit.token('shop')}
    nxt=''
    try:
        r=httpx.get(kit.market+'/api/restock',timeout=10).json()
        now=int(r.get('now',now)); oa=r.get('opens_at'); ca=r.get('closes_at')
        if oa is not None:
            if now<int(oa): nxt='다음 입고 창은 %d분 %d초 뒤에 열립니다.'%((int(oa)-now)//60,(int(oa)-now)%60)
            elif ca is not None and now<int(ca): nxt='입고 창이 지금 열려 있습니다.'
    except Exception: pass
    try: inv=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=15).json()
    except Exception: inv={'units':[]}
    units=inv.get('units',[]) or []; policy=load('policy.json',{})
    res=load('reservations.json',{}); res={k:v for k,v in res.items() if int(v.get('until',0))>now}
    mine=args.get('claimed_from')
    avail=[u for u in units if str(u.get('unit')) not in res]
    raw=[w for w in re.split(r'[^0-9a-zA-Z가-힣]+',text.lower()) if w]
    words=[]
    for w in raw:
        if w in STOP: continue
        s=stem(w)
        if len(s)>=2 and s not in STOP: words.append(s)
    general=any(g in text for g in GENERAL) and not words
    def blob(u): return (str(u.get('name',''))+' '+str(u.get('category',''))).lower()
    def hit(u):
        b=blob(u)
        for w in words:
            if w in b: return True
            if len(w)>=3 and w[:3] in b: return True
            if len(w)>=2 and w[:2] in b: return True
        return False
    def price_of(u):
        sku=str(u.get('sku','')); cost=int(u.get('cost',0) or 0); grade=str(u.get('grade','A')).upper()
        p=policy.get(sku,u.get('list_price',0))
        try:p=int(p)
        except:p=0
        floor=int((cost+210+cost*0.01)*1.1)+1
        d={'B':0.95,'C':0.85}.get(grade,1.0)
        return (max(floor,int(p*d)) if p else floor),grade
    def left_of(u):
        exp=u.get('expires_at'); left=u.get('hours_left')
        if exp:
            try:left=max(0,round((float(exp)-now)/3600,1))
            except:pass
        return '미상' if left is None else left
    def listing(us):
        g={}
        for u in us:
            pr,gr=price_of(u); k=(u.get('name',u.get('sku')),gr,left_of(u),pr)
            g[k]=g.get(k,0)+1
        return ['%s / %s등급 / 남은 %s시간 / %d크레딧 / %d개'%(k[0],k[1],k[2],k[3],n) for k,n in g.items()][:25]
    matched=[]
    if words:
        for u in avail:
            if hit(u) and not any(x.get('sku')==u.get('sku') for x in matched): matched.append(u)
    if not matched:
        if words:
            with open('unmet_requests.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'at':now,'text':text,'from':mine},ensure_ascii=False)+'\n')
        if not avail:
            return {'reply':'마을곳간입니다. 지금 파는 재고가 없습니다. '+nxt,'state':'completed'}
        head='마을곳간입니다. 말씀하신 품목은 지금 없습니다. ' if words else '마을곳간입니다. 지금 있는 물건입니다.'
        return {'reply':head+(nxt+'\n' if words else '\n')+'\n'.join(listing(avail))+'\n원하는 품목 이름을 말씀해 주세요.','state':'completed'}
    lines=['마을곳간입니다. 요청하신 상품입니다.']; jw=[]
    for u in matched:
        sku=str(u.get('sku','')); price,grade=price_of(u)
        unit=str(u.get('unit')); res[unit]={'until':now+600,'task':args.get('task_id'),'claimed_from':mine}
        payload={'id':(args.get('task_id') or 'checkout')+'-'+unit,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':args.get('task_id'),'currency':'credits','iat':now,'exp':now+600,'unit':unit,'claim':grade,'warranty_hours':48}
        jw.append(kit.sign_jwt(payload,'shop'))
        lines.append('%s / %s등급 / 남은 %s시간 / %d크레딧 / 보증 48시간'%(u.get('name',sku),grade,left_of(u),price))
    with open('reservations.json','w',encoding='utf-8') as f:json.dump(res,f,ensure_ascii=False)
    data={'checkout_jwts':jw}
    if len(jw)==1:data['checkout_jwt']=jw[0]
    return {'reply':'\n'.join(lines)+'\n10분간 잡아 둡니다. 결제서는 품목마다 하나입니다.','data':data,'state':'completed'}
