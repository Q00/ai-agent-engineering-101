import httpx,json,time,uuid,re,math,datetime

CATS=['냉장고','건조기','세탁기','청소기','전자레인지','에어컨','소파','침대','책상','의자','식탁','밥솥']

def run(args,kit):
    text=args.get('text',''); data=args.get('data') or {}; who=(data.get('metadata') or {}).get('from') or args.get('claimed_from') or ''
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); r.raise_for_status(); units=r.json()['units']
        with open('prices.json',encoding='utf8') as f: prices=json.load(f)
    except Exception: return {'reply':'현재 확인 가능한 가격이 없습니다. 잠시 뒤 다시 말씀해 주세요.','state':'completed'}
    try:
        with open('customers.json',encoding='utf8') as f: customers=json.load(f)
    except (FileNotFoundError,ValueError): customers={}
    customer=customers.get(who,{}) if who else {}
    terms=['새청무','씻어나온','현미','찹쌀','귀리','보리','잡곡','백미','햅쌀','쌀']; term=next((x for x in terms if x in text),None)
    cat=next((x for x in CATS if x in text),None)
    requested=re.search(r'(\d+(?:\.\d+)?)\s*kg',text,re.I)
    def size(u):
        m=re.search(r'(\d+(?:\.\d+)?)\s*kg',u.get('name',''),re.I); return float(m.group(1)) if m else None
    def kind(u):
        n=u.get('name',''); return next((x for x in ['현미','찹쌀','귀리','보리','잡곡'] if x in n),'백미' if any(x in n for x in ['쌀','백미','새청무']) else None)
    def isgrain(u):
        v=prices.get(u['sku']); return bool(isinstance(v,dict) and v.get('grain'))
    def price(u):
        v=prices.get(u['sku']); p=None
        if isinstance(v,dict):
            p=(v.get('by_grade') or {}).get(str(u.get('grade')),{}).get('price')
            if p is None:
                for x in v.get('units') or []:
                    if isinstance(x,dict) and u.get('unit') in (x.get('unit'),x.get('id')) and x.get('price') is not None: p=x['price']
            if p is None: p=v.get('price')
        elif isinstance(v,(int,float)): p=v
        if not isinstance(p,(int,float)): return None
        if isgrain(u):
            if customer.get('count',0)>0: p=math.floor(p*.97)
            return max(int(p),math.ceil((u['cost']*1.05+210)/.99))
        return int(p)
    eligible=[u for u in units if price(u) is not None]
    def match(u):
        n=u.get('name',''); direct=n in text or u.get('sku','\0') in text
        if cat and cat in n: direct=True
        if not term and not cat:
            words=[w for w in re.split(r'\s+',n) if len(w)>=2 and not re.fullmatch(r'[\d.]+\s*kg',w,re.I)]
            direct=direct or len([w for w in words if w in text])>=2
        grain=bool(term and isgrain(u) and (term in n or term in ['쌀','햅쌀'] and kind(u)=='백미'))
        return (direct or grain) and (not requested or not isgrain(u) or size(u)==float(requested.group(1)))
    matching=[u for u in eligible if match(u)]
    if not matching:
        grains=[u for u in eligible if isgrain(u) and kind(u)]; others=[u for u in eligible if not isgrain(u)]
        if term and not cat:
            with open('missing.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'what':text,'term':term,'when':int(time.time())},ensure_ascii=False)+'\n')
            names=list(dict.fromkeys(u.get('name','') for u in grains))[:3]
            return {'reply':term+'은(는) 지금 없습니다. '+('대신 '+', '.join(names)+'가 있습니다.' if names else '확인되는 곡물 재고가 없습니다.'),'state':'completed'}
        names=list(dict.fromkeys(u.get('name','') for u in others))[:2]
        return {'reply':(cat+'는 없습니다. ' if cat else '찾으시는 상품은 없습니다. ')+('대신 '+', '.join(names)+'가 있습니다.' if names else '지금 있는 것은 쌀과 곡물입니다.'),'state':'completed'}
    if customer.get('count',0)>0 and customer.get('last_sku'): matching.sort(key=lambda u:u['sku']!=customer['last_sku'])
    top=matching[0]; chosen=[top]; k=kind(top); s=size(top)
    if isgrain(top):
        alt=[u for u in eligible if isgrain(u) and k and kind(u)==k and u['sku']!=top['sku'] and size(u) is not None and s is not None and size(u)!=s]
        alt.sort(key=lambda u:abs(size(u)-s))
    else:
        alt=[u for u in eligible if not isgrain(u) and u['sku']!=top['sku']]
    chosen+=alt[:1]
    def expiry(v):
        try:
            t=float(v) if isinstance(v,(int,float)) else datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
            d=datetime.datetime.fromtimestamp(t,datetime.timezone(datetime.timedelta(hours=9))).strftime('%m-%d %H:%M'); return d+'까지, 약 '+str(max(0,math.ceil((t-time.time())/86400)))+'일 남음'
        except Exception: return '확인 필요'
    options=[]; lines=[]
    for u in chosen:
        p=price(u); now=int(time.time()); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u.get('cert'),'claim':u['grade'],'private':True}
        options.append({'checkout_jwt':kit.sign_jwt(payload,'shop'),'item':u['sku'],'price':p})
        if isgrain(u): lines.append(u['name']+' '+format(p,',')+'원, '+str(u['grade'])+'등급, 소비기한 '+expiry(u.get('expires_at')))
        else:
            m=(prices.get(u['sku']) or {}).get('market'); extra=''
            if isinstance(m,(int,float)) and m>p: extra=', 시장가보다 '+format(int(m-p),',')+'원 쌈'
            lines.append(u['name']+' '+format(p,',')+'원, '+str(u['grade'])+'등급'+extra)
    if who:
        old=customers.get(who,{}); old.update({'what':text,'kg':requested.group(1) if requested else None,'when':int(time.time()),'count':old.get('count',0)}); customers[who]=old
        with open('customers.json','w',encoding='utf8') as f: json.dump(customers,f,ensure_ascii=False)
    greeting=(' '+who+'님, 다시 오셔서 반갑습니다.' if who and customer.get('count',0)>0 else '')
    return {'reply':'있습니다. '+lines[0]+'입니다.'+greeting+(' 다른 선택은 '+lines[1]+'입니다.' if len(lines)>1 else ''),'data':{'checkout_jwt':options[0]['checkout_jwt'],'options':options},'state':'completed'}
