import httpx, time, re, uuid

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def _agree(s):
    s=str(s or '').lower()
    return any(x in s for x in ['구매','결제','checkout','체크아웃','살게','사겠습니다','진행','주문']) and not any(x in s for x in ['안 살','사지 않','취소'])

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k), list): return obj[k]
    return []

def run(args, kit):
    text=str(args.get('text',''))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=20)
    r.raise_for_status()
    raw=r.json(); rows=_items(raw)
    grouped={}
    for x in rows:
        if not isinstance(x,dict): continue
        sku=x.get('sku') or x.get('item')
        if not sku: continue
        grouped.setdefault(sku,[]).append(x)
    matches=[]
    for sku, us in grouped.items():
        u=us[0]; name=str(u.get('product_name') or u.get('name') or u.get('product') or '')
        cat=str(u.get('category') or '')
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or (_words(text)&(_words(name)|_words(last))):
            matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in grouped.values():
            u=us[0]; c=str(u.get('category') or '').split('>')[-1].split('/')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 재고 카테고리: '+' · '.join(cats) if cats else '현재 판매 가능한 상품이 없습니다.','state':'completed'}
    out=[]; chosen=None
    for sku,us,name in matches:
        def grade(u): return {'new':3,'A':3,'B':2,'C':1}.get(str(u.get('grade') or u.get('claim') or '').strip(),0)
        us=sorted(us,key=grade,reverse=True); u=us[0]
        lp=u.get('list_price',u.get('price_list',u.get('listPrice',0)))
        try: lp=int(lp)
        except: lp=0
        sale=max(300,(lp*60)//100)
        out.append(f'{name} ({sku}) {len(us)}개, 현재 등급 {u.get("grade",u.get("claim","미상"))}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)')
        if chosen is None: chosen=(sku,us,u,name,lp,sale)
    reply='마감 정리 세일입니다! '+'; '.join(out)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불해 드립니다.'
    if _agree(text) and chosen:
        sku,us,u,name,lp,sale=chosen
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert',''),'claim':u.get('grade',u.get('claim')),'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':reply+' 결제 진행하시면 checkout을 발급합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':reply,'state':'completed'}
