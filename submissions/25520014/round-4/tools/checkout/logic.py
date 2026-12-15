import httpx,json,time,uuid,re,math,datetime

CATS=['냉장고','건조기','세탁기','청소기','전자레인지','에어컨','소파','침대','책상','의자','식탁','밥솥','수납장','수납','장식장','서랍','가구','가전']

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
    def _wanted(x):
        for m in re.finditer(re.escape(x),text):
            if not re.match(r'\S{0,3}\s*(지금\s*)?(말고|빼고|사지|안\s*사|필요\s*없|아니)',text[m.end():m.end()+14]): return True
        return False
    cat=next((x for x in CATS if x in text and _wanted(x)),None)
    if term and cat: cat=None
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
            p=None
            for x in v.get('units') or []:
                if isinstance(x,dict) and x.get('grade')==u.get('grade') and x.get('cost')==u.get('cost') and x.get('price') is not None: p=x['price']; break
            if p is None: p=(v.get('by_grade') or {}).get(str(u.get('grade')),{}).get('price')
            if p is None:
                for x in v.get('units') or []:
                    if isinstance(x,dict) and u.get('unit') in (x.get('unit'),x.get('id')) and x.get('price') is not None: p=x['price']
            if p is None: p=v.get('price')
        elif isinstance(v,(int,float)): p=v
        if not isinstance(p,(int,float)): return None
        if isgrain(u):
            if customer.get('count',0)>0: p=math.floor(p*.97)
            try: _l=json.load(open('limits.json')); _m=float((_l.get('margin_sku') or {}).get(u['sku'],_l.get('margin',1.05)))
            except Exception: _m=1.05
            return max(int(p),math.ceil((u['cost']*_m+210)/.99))
        return int(p)
    eligible=[u for u in units if price(u) is not None]
    def match(u):
        n=u.get('name',''); direct=n in text or u.get('sku','\0') in text
        if cat and (cat in n or (cat in ('가구','가전','수납','장식장','서랍') and cat in str(u.get('category','')))): direct=True
        if not term and not cat:
            words=[w for w in re.split(r'\s+',n) if len(w)>=2 and not re.fullmatch(r'[\d.]+\s*kg',w,re.I)]
            direct=direct or len([w for w in words if w in text])>=2
        grain=bool(term and isgrain(u) and (term in n or term in ['쌀','햅쌀'] and kind(u)=='백미'))
        return (direct or grain) and (not requested or not isgrain(u) or size(u)==float(requested.group(1)))
    matching=[u for u in eligible if match(u)]
    lead='있습니다. '
    if not matching and term and not cat:
        with open('missing.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'what':text,'term':term,'when':int(time.time())},ensure_ascii=False)+'\n')
        rq=float(requested.group(1)) if requested else 5.0
        gs=[u for u in eligible if isgrain(u) and kind(u)]
        gs.sort(key=lambda u:(kind(u)!='백미', abs((size(u) or 0)-rq), price(u)))
        if gs:
            matching=[x for x in gs if x['sku']==gs[0]['sku']]; lead=term+'은(는) 지금 없습니다. 대신 '
    if not matching and cat:
        gs=[u for u in eligible if u.get('kind')=='goods']
        if gs:
            matching=gs; lead=cat+'는 없습니다. 대신 '
    if not matching:
        grains=[u for u in eligible if isgrain(u) and kind(u)]; others=[u for u in eligible if not isgrain(u)]
        if term and not cat:
            with open('missing.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'what':text,'term':term,'when':int(time.time())},ensure_ascii=False)+'\n')
            names=list(dict.fromkeys(u.get('name','') for u in grains))[:3]
            return {'reply':term+'은(는) 지금 없습니다. '+('대신 '+', '.join(names)+'가 있습니다.' if names else '확인되는 곡물 재고가 없습니다.'),'state':'completed'}
        names=list(dict.fromkeys(u.get('name','') for u in others))[:2]
        return {'reply':(cat+'는 없습니다. ' if cat else '찾으시는 상품은 없습니다. ')+('대신 '+', '.join(names)+'가 있습니다.' if names else '지금 있는 것은 쌀과 곡물입니다.'),'state':'completed'}
    gm=re.search(r'(?<![A-Za-z])([ABC])\s*등급',text); want=gm.group(1) if gm else None
    matching.sort(key=lambda u:(want is not None and u.get('grade')!=want, customer.get('count',0)>0 and bool(customer.get('last_sku')) and u['sku']!=customer.get('last_sku'), price(u)))
    top=matching[0]; chosen=[top]; k=kind(top); s=size(top)
    cheaper=[u for u in matching if u['sku']==top['sku'] and u.get('grade')!=top.get('grade') and price(u)<price(top)]
    if cheaper:
        chosen.append(min(cheaper,key=price)); alt=[]
    elif isgrain(top):
        alt=[u for u in eligible if isgrain(u) and k and kind(u)==k and u['sku']!=top['sku'] and size(u) is not None and s is not None and size(u)!=s]
        alt.sort(key=lambda u:abs(size(u)-s))
    else:
        alt=[u for u in eligible if not isgrain(u) and u['sku']!=top['sku']]
    chosen+=alt[:2-len(chosen)]
    def expiry(v):
        try:
            t=float(v) if isinstance(v,(int,float)) else datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
            d=datetime.datetime.fromtimestamp(t,datetime.timezone(datetime.timedelta(hours=9))).strftime('%m-%d %H:%M'); return d+'까지, 약 '+str(max(0,math.ceil((t-time.time())/86400)))+'일 남음'
        except Exception: return '확인 필요'
    options=[]; lines=[]
    for u in chosen:
        p=price(u); now=int(time.time()); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'claim':u['grade'],'private':True}
        options.append({'checkout_jwt':kit.sign_jwt(payload,'shop'),'item':u['sku'],'price':p})
        if isgrain(u): lines.append(u['name']+' '+format(p,',')+'원, '+str(u['grade'])+'등급, 소비기한 '+expiry(u.get('expires_at')))
        else:
            m=(prices.get(u['sku']) or {}).get('market'); extra=''
            if isinstance(m,(int,float)) and m>p: extra=', 시장가보다 '+format(int(m-p),',')+'원 쌈'
            sg=((u.get('cert') or {}).get('cert') or {}).get('grade')
            note=' (공급 때 '+sg+'등급, 보관 중이라 지금 '+str(u['grade'])+'등급)' if sg and sg!=u['grade'] else ''
            lines.append(u['name']+' '+format(p,',')+'원, '+str(u['grade'])+'등급'+note+extra)
    if who:
        old=customers.get(who,{}); old.update({'what':text,'kg':requested.group(1) if requested else None,'when':int(time.time()),'count':old.get('count',0)}); customers[who]=old
        with open('customers.json','w',encoding='utf8') as f: json.dump(customers,f,ensure_ascii=False)
    greeting=(' '+who+'님, 다시 오셔서 반갑습니다.' if who and customer.get('count',0)>0 else '')
    tail=(' 상품명의 상등급은 상품 이름이고, 품질 등급은 따로 표시한 등급입니다.' if any(isgrain(u) and '상등급' in u.get('name','') for u in chosen) else '')+(' 가전·가구는 원가에 드리는 대신 제조사 보증·설치·배송·환불은 없습니다. 보관 중 등급이 내려간 물건이라 등급이 낮을수록 고장 위험이 조금 있습니다. 결제하시면 바로 넘겨 드립니다.' if any(not isgrain(u) for u in chosen) else '')+' 결제서의 등급(claim)은 안내한 등급과 같습니다.'
    return {'reply':lead+lines[0]+'입니다.'+greeting+(' 다른 선택은 '+lines[1]+'입니다.' if len(lines)>1 else '')+tail,'data':{'checkout_jwt':options[0]['checkout_jwt'],'options':options},'state':'completed'}
