import json,re,os,time,math,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
GR={'A':0,'B':1,'C':2}
HOLD='customers/_held.json'
def hl(u):
    try:return (float(u.get('expires_at'))-time.time())/3600
    except:return None
def rnd(x):return int(math.ceil(x/100.0)*100)
def pr(u,lp=0):
    c=float(u.get('cost') or 0); p=rnd((c*1.45+210)/.99); fl=rnd((c*1.03+210)/.99)
    if lp:p=min(p,max(fl,rnd(lp*.69)))
    h=hl(u)
    if h is not None and h<12:p=max(fl,rnd(p*.85))
    return p
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    us=[u for u in us if hl(u) is None or hl(u)>.5]
    try:H=json.load(open(HOLD))
    except:H={}
    H={k:v for k,v in H.items() if isinstance(v,dict) and now-v.get('ts',0)<600}
    us=[u for u in us if u.get('unit') not in H or H[u['unit']].get('who')==who]
    try:
        z=httpx.get(kit.market+'/api/catalog',timeout=8).json(); z=z.get('items',z) if isinstance(z,dict) else z; LP={x['sku']:float(x.get('list_price') or 0) for x in z if x.get('sku')}
    except:LP={}
    sk=set(re.findall(r'(?i)G[0-9a-f]{8}',t)); G={}
    for u in us:G.setdefault(u['sku'],[]).append(u)
    picks=[s for s in G if s.lower() in {x.lower() for x in sk}]
    if not picks:
        for s,uu in G.items():
            if any(w in uu[0].get('name','') for w in re.findall(r'[가-힣]{2,}',t)):
                picks.append(s)
            if len(picks)>=3:break
    js=[];items=[]
    for s in picks[:3]:
        g=sorted(G[s],key=lambda u:(GR.get(u.get('grade'),3),-(hl(u) or 1e9)))
        u=g[0]; p=pr(u,LP.get(s,0)); k=u['unit']+'-'+str(int(now*1000))
        js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        H[u['unit']]={'who':who,'ts':int(now)}; items.append({'상품':u.get('name'), 'SKU':s,'개당':p,'등급':u.get('grade'),'소비기한_시간':int(hl(u)) if hl(u) is not None else None})
    if items:
        plain=' / '.join(f"{x['상품']} {x['개당']:,}크레딧, {x['등급']}등급" for x in items)+'입니다. 서명된 checkout_jwt를 함께 보내드리니 바로 결제하시면 됩니다.'
        os.makedirs('customers',exist_ok=True);json.dump(H,open(HOLD,'w'))
    else:
        plain='죄송합니다, 찾으시는 상품은 지금 없습니다.';os.makedirs('logs',exist_ok=True);open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':t},ensure_ascii=False)+'\n')
    out={'text':plain}
    if js:out['data']={'checkout_jwt':js[0],'checkout_jwts':js}
    return out
