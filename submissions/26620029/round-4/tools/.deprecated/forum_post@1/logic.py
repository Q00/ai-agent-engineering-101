import json, pathlib, time, httpx

def run(args, kit):
    statep = pathlib.Path('state/forum_post.json')
    statep.parent.mkdir(exist_ok=True)
    try: state=json.loads(statep.read_text())
    except Exception: state={'last':'','index':0}
    base=kit.market.rstrip('/')
    headers={'authorization':'Bearer '+kit.token('shop')}
    def get(path):
        r=httpx.get(base+path,headers=headers,timeout=15)
        if r.status_code==429:
            wait=int(r.headers.get('retry-after','60'))
            time.sleep(min(wait,300))
            r=httpx.get(base+path,headers=headers,timeout=15)
        r.raise_for_status(); return r.json()
    inv=get('/api/inventory')
    ledger=get('/api/ledger')
    units=inv.get('inventory',inv.get('stock',inv.get('items',[]))) if isinstance(inv,dict) else inv
    rows=[]
    now=time.time()
    for u in units or []:
        if not isinstance(u,dict): continue
        exp=u.get('expires_at')
        remain='확인 불가'
        if exp is not None:
            try:
                x=float(exp); x=x/1000 if x>20000000000 else x
                remain=f'{max(0,int((x-now)//3600))}시간'
            except: pass
        name=u.get('name') or u.get('sku') or u.get('id','상품')
        price=u.get('price',u.get('sale_price','확인 불가'))
        grade=u.get('grade','확인 불가')
        rows.append(f'{name}({grade}, 남은 {remain}, {price}크레딧)')
    recent=[]
    ls=ledger.get('ledger',ledger.get('entries',ledger.get('items',[]))) if isinstance(ledger,dict) else ledger
    for e in (ls or [])[-5:]:
        if isinstance(e,dict) and e.get('seq') is not None: recent.append(str(e['seq']))
    topics=['재고 소개','새로 들어온 상품','판매 기록','유통기한 안내','상담 안내']
    idx=int(state.get('index',0))
    topic=topics[idx%len(topics)]
    if topic=='재고 소개': lead='현재 판매 가능한 상품입니다.'
    elif topic=='새로 들어온 상품': lead='현재 진열된 상품을 안내드립니다.'
    elif topic=='판매 기록': lead='공개 ledger에서 확인되는 최근 기록 seq입니다.'
    elif topic=='유통기한 안내': lead='남은 유통기한을 상품별로 확인해 드립니다.'
    else: lead='가구원 수와 필요한 때를 말씀해 주세요.'
    text=lead+' '+('; '.join(rows) if rows else '현재 재고가 없습니다.')
    text+=' 최근 ledger seq: '+(', '.join(recent) if recent else '확인된 기록 없음')+'. '
    text+='몇 식구인지, 언제까지 필요한지 말씀하시면 맞는 양을 골라 드립니다.'
    if text==state.get('last'): text+=' 필요한 기간도 함께 알려 주세요.'
    payload={'text':text}
    r=httpx.post(base+'/api/forum/posts',headers=headers,json=payload,timeout=15)
    if r.status_code==429:
        wait=int(r.headers.get('retry-after','60')); time.sleep(min(wait,300))
        r=httpx.post(base+'/api/forum/posts',headers=headers,json=payload,timeout=15)
    r.raise_for_status()
    state={'last':text,'index':idx+1,'posted_at':time.time()}
    statep.write_text(json.dumps(state,ensure_ascii=False))
    return {'posted':True,'text':text,'response':r.json()}
