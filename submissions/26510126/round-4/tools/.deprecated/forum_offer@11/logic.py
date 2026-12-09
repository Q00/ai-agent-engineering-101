import datetime,httpx
KST=datetime.timezone(datetime.timedelta(hours=9))

def offer_text(u,kit):
    p=int(u.get('list_price',0))
    e=''
    if u.get('expires_at'):
        e=f"유통기한 {datetime.datetime.fromtimestamp(u['expires_at'],KST):%Y-%m-%d %H:%M KST}. "
    return f"안녕하세요, {kit.name} 가게입니다. {u.get('name','상품')} 1개, SKU {u.get('sku')}, 현재 재고 등급 {u.get('grade','미확인')}, 가격 {p:,}원입니다. {e}실물 상태는 별도 확인하지 않았습니다. 구매 전 재고와 유통기한을 문의해 주세요. {kit.shop_url.rstrip('/')}/.well-known/agent-card.json"

def run(args,kit):
    text=args.get('correction')
    if text is None: text=args.get('text')
    if text is not None:
        if not isinstance(text,str) or not text.strip() or len(text)>1000:return {'error':'text must be a nonempty string of at most 1000 characters'}
    else:
        h={'authorization':'Bearer '+kit.token('shop')}
        r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20)
        j=r.json(); x=j.get('result',j)
        if isinstance(x,dict) and '/api/inventory' in x:x=x['/api/inventory']
        data=x.get('data',x) if isinstance(x,dict) else {}
        us=[u for u in data.get('units',[]) if not args.get('sku') or u.get('sku')==args['sku']]
        if not us:return {'error':'no suitable inventory'}
        text=offer_text(us[0],kit)
    if kit.testing:return {'text':text}
    r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text},timeout=20)
    return {'status':r.status_code,'body':r.text,'text':text}