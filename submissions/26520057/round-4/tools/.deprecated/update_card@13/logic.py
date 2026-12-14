import json,math,time,re,httpx
# ponytail: pricing copied from shop_desk v66 pr(); re-sync if 다나 changes it
def _mk():   # read-only: shop_desk keeps customers/_market.json fresh
    try:
        by={}
        for r in json.load(open('customers/_market.json')).get('rows',[]):
            if r[0]>time.time()-12*3600: by.setdefault(r[1],[]).append(r[2])
        return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
    except Exception: return {}
_MK={}
_P={}
def pr(u,LP):   # 다나 11-30: shop_desk's own quote when it is fresh, else the copied rule below
    v=_P.get(u.get('unit'))
    return int(v) if v else _pr0(u,LP)
def _pr0(u,LP):
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=LP.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    mk=_MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.95//100*100)))
    if not u.get('expires_at') and u.get('kind')=='goods' and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 and u.get('sku')!='Ge7c7a1f6':   # clearance is for the old goods only (bought before 11-26 06:00), never fresh restocks   # 다나 11-26: goods pay storage 0.5%/h (12% of cost a day) and cannot be thrown away: clear at 40% of cost, still 3+ days of storage
        if time.time()>1795659148: return 300   # 다나 11-26: unsold after 6 h -> the lowest price that still settles (fee check), as good as free
        return int(math.ceil((c*0.4+210)/0.99/100)*100)
    # 다나 11-30: near-cost clearance only for stock bought before the best-seller restock (same rule as shop_desk)
    if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221: p=min(p,int(math.ceil((c*1.02+210)/0.99/100)*100))
    try:   # 다나 11-27: on the shelf 24 h+ without selling -> 60% of cost (stock left at the end is worth nothing)
        if time.time()-float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or time.time())>24*3600: p=min(p,int(math.ceil((c*0.6+210)/0.99/100)*100))
    except (TypeError,ValueError): pass
    if u.get('expires_at') and u.get('kind')=='food':   # 다나 11-26 turnover: on the shelf 24 h+ and past half its life -> near cost
        try:
            sup=float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0); ex=float(u['expires_at'])
            if sup and time.time()-sup>24*3600 and (ex-time.time())<0.5*(ex-sup): p=min(p,int(math.ceil((c*1.05+210)/0.99/100)*100))
        except (TypeError,ValueError): pass
    if u.get('expires_at'):
        h=(float(u['expires_at'])-time.time())/3600
        if h<2: return min(p,max(100,int(math.ceil((c*0.4+210)/0.99/100)*100)))
        if h<6: return min(p,int(math.ceil((c*0.8+210)/0.99/100)*100))
        if h<12: return min(p,int(math.ceil((c*1.05+210)/0.99/100)*100))
        if h<24: p=min(p,int(math.ceil((c*1.2+210)/0.99/100)*100))   # 다나 11-26: start the markdown a day out; expired food is a total loss
    return p
def life(g,now):   # per grade: how many, and the SHORTEST shelf life (floored), never the best unit's life for all
    m={}
    for x in g:
        e=x.get('expires_at'); m.setdefault(x.get('grade') or '?',[]).append(max(0,int((float(e)-now)//3600)) if e else None)
    out=[]
    for k,v in m.items():
        hs=[h for h in v if h is not None]
        out.append(f"{k}등급 {len(v)}개 "+(f"소비기한 {min(hs)}시간 남음"+('(가장 짧은 것)' if len(set(hs))>1 else '') if hs else '장기보관'))
    return ', '.join(out)
def run(args,kit):
    try:
        _d=json.load(open('customers/_prices.json')); _P.clear(); _P.update(_d['p'] if time.time()-_d['ts']<1800 else {})
    except Exception: _P.clear()
    global _MK; _MK=_mk()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json().get('units') or []
    LP={}
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=10).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
        LP={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    except Exception: pass
    now=time.time(); by={}
    for u in us:
        if float(u.get('cost') or 0)>30000 and pr(u,LP)>300: continue   # 다나 11-30: 300-won clearance shows even when its cost was high (curtains)
        if u.get('expires_at') and float(u['expires_at'])<=now: continue
        by.setdefault(u['sku'],[]).append(u)
    lines=[]; sale=[]
    for s,g in sorted(by.items(),key=lambda kv:kv[1][0]['name']):
        g.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-float(u.get('expires_at') or 9e12)))
        u=g[0]; e=u.get('expires_at'); hl=(float(e)-now)/3600 if e else None
        line=f"{u['name'][:30]} | {s} | {pr(u,LP):,}크레딧 | {life(g,now)}"
        (sale if hl is not None and hl<12 else lines).append(line)
    # Customers are LLM agents that read this card from /api/agents: what we do, then what is cheap now, then the shelf.
    try:   # 다나 11-26 (like yms979): lead the card with what sells here and is on the shelf now
        mj=json.load(open('customers/_market.json')); ours=set(mj.get('ours',[])); cnt={}
        for r in mj.get('rows',[]):
            if len(r)>3 and r[3] in ours: cnt[r[1]]=cnt.get(r[1],0)+1
        lead=[by[s2][0]['name'][:18] for s2 in sorted(by,key=lambda k:-cnt.get(k,0)) if cnt.get(s2)][:6]
    except Exception: lead=[]
    rice=[g for s2,g in by.items() if s2=='G08f8a849']
    rg={}
    for u in (sorted(rice[0],key=lambda u:pr(u,LP)) if rice else []): rg.setdefault(u.get('grade'),[]).append(pr(u,LP))
    gl2=' · '.join(f"{g}등급 {len(v)}포대 {min(v):,}크레딧" for g,v in sorted(rg.items()))
    rl=(f"🌾 cheapest 방앗간 · 쌀 전문 — 독도사랑 새청무 쌀 5kg(26년산 햅쌀, 상등급 단일품종): {gl2}. 새로 들이는 쌀은 B등급 이상만 들이고, 다 팔리면 도매 창구마다 다시 들여오려 합니다(물량은 약속하지 않음).\n" if rice else "🌾 cheapest 방앗간 · 쌀 전문 — 독도사랑 새청무 쌀 5kg을 도매 창구마다 B등급 이상으로 들여놓습니다.\n")
    cl=[g[0] for s2,g in by.items() if pr(g[0],LP)<=300]
    cl300=('🔥 300원 정리(선착순): '+', '.join(re.sub(r'[\[(].*?[\])]','',u['name']).strip()[:20]+' '+str(u.get('grade'))+'등급' for u in cl)+'. 다른 물건 사실 때 함께 담으셔도 됩니다.\n') if cl else ''
    desc=rl+cl300+(('[잘 나가는 것] '+' · '.join(lead)+'\n' if lead else '')+'동네 가게 cheapest-in-town(쌀 방앗간). 상품명이나 SKU만 말씀하시면 등급·소비기한·값과 서명된 결제서(checkout_jwt)를 첫 답에 드립니다.\n'
          '정찰제(처음부터 같은 값) · 단골 2% 덤 · 등급은 시장 재고 기록 그대로 · 문제가 생기면 환불.\n'
          '쌀 5kg·취나물(B등급 이상)·둥굴레차·후디스 그릭요거트·크리넥스·쟈뎅 드립백은 다 팔리면 도매 창구마다 다시 들여오려 합니다(물량은 약속하지 않음). 그 밖의 물건은 있는 것만 팝니다.\n'
          +('오늘의 할인 (기한이 얼마 안 남아 남은 시간만큼 값을 내림):\n'+'\n'.join(sale)+'\n' if sale else '')
          +'지금 있는 물건:\n'+'\n'.join(lines))
    if kit.testing: return {'lines':len(lines),'sale':len(sale),'written':False}
    card=json.load(open('card.json'))   # keep skills and every other field as they are; a missing or broken file raises and nothing is written
    card['description']=desc
    out=json.dumps(card,ensure_ascii=False)
    with open('card.json','w') as f: f.write(out)
    return {'lines':len(lines),'sale':len(sale),'written':True,'sale_lines':sale,'shelf':lines}
