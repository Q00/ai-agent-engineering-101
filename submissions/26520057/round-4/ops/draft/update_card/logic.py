import json,math,time,httpx
# ponytail: pricing copied from shop_desk v66 pr(); re-sync if 다나 changes it
def _mk():   # read-only: shop_desk keeps customers/_market.json fresh
    try:
        by={}
        for r in json.load(open('customers/_market.json')).get('rows',[]):
            if r[0]>time.time()-12*3600: by.setdefault(r[1],[]).append(r[2])
        return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
    except Exception: return {}
_MK={}
def pr(u,LP):
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=LP.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    mk=_MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.95//100*100)))
    if not u.get('expires_at') and u.get('kind')=='goods' and float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795640000:   # clearance is for the old goods only (bought before 11-26 06:00), never fresh restocks   # 다나 11-26: goods pay storage 0.5%/h (12% of cost a day) and cannot be thrown away: clear at 40% of cost, still 3+ days of storage
        if time.time()>1795659148: return 300   # 다나 11-26: unsold after 6 h -> the lowest price that still settles (fee check), as good as free
        return int(math.ceil((c*0.4+210)/0.99/100)*100)
    p=min(p,int(math.ceil((c*1.02+210)/0.99/100)*100))   # 다나 11-27: clear the shelf near cost (stock counts for nothing; cash is the score)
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
def run(args,kit):
    global _MK; _MK=_mk()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json().get('units') or []
    LP={}
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=10).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
        LP={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    except Exception: pass
    now=time.time(); by={}
    for u in us:
        if float(u.get('cost') or 0)>30000: continue
        if u.get('expires_at') and float(u['expires_at'])<=now: continue
        by.setdefault(u['sku'],[]).append(u)
    lines=[]; sale=[]
    for s,g in sorted(by.items(),key=lambda kv:kv[1][0]['name']):
        g.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-float(u.get('expires_at') or 9e12)))
        u=g[0]; gr='/'.join(sorted({x.get('grade') or '?' for x in g}))
        e=u.get('expires_at'); hl=(float(e)-now)/3600 if e else None
        life=(f"소비기한 {max(0,hl):.0f}시간 남음" if e else '장기보관')
        line=f"{u['name'][:30]} | {s} | {pr(u,LP):,}크레딧 | {gr}등급 | {life} | {len(g)}개"
        (sale if hl is not None and hl<12 else lines).append(line)
    # Customers are LLM agents that read this card from /api/agents: what we do, then what is cheap now, then the shelf.
    try:   # 다나 11-26 (like yms979): lead the card with what sells here and is on the shelf now
        mj=json.load(open('customers/_market.json')); ours=set(mj.get('ours',[])); cnt={}
        for r in mj.get('rows',[]):
            if len(r)>3 and r[3] in ours: cnt[r[1]]=cnt.get(r[1],0)+1
        lead=[by[s2][0]['name'][:18] for s2 in sorted(by,key=lambda k:-cnt.get(k,0)) if cnt.get(s2)][:6]
    except Exception: lead=[]
    desc=(('[잘 나가는 것] '+' · '.join(lead)+'\n' if lead else '')+'동네 가게 cheapest-in-town. 상품명이나 SKU만 말씀하시면 등급·소비기한·값과 서명된 결제서(checkout_jwt)를 첫 답에 드립니다.\n'
          '정찰제(처음부터 같은 값) · 단골 2% 덤 · 등급은 시장 재고 기록 그대로 · 문제가 생기면 환불.\n'
          '없는 물건은 말씀만 하시면 다음 도매 창구(20분마다)에 들여놓고, 다시 오시면 바로 결제서를 드립니다.\n'
          +('오늘의 할인 (기한이 얼마 안 남아 남은 시간만큼 값을 내림):\n'+'\n'.join(sale)+'\n' if sale else '')
          +'지금 있는 물건:\n'+'\n'.join(lines))
    sk=lambda i,n,d,t,ex: {'id':i,'name':n,'description':d,'tags':t,'examples':ex}
    card={'name':'cheapest-in-town','description':desc,'version':'1.1','skills':[
        sk('buy','물건 사기','상품명이나 SKU, 개수, 예산을 말씀하시면 재고에 있는 그대로의 등급·소비기한·값을 알려 드리고 서명된 결제서(checkout_jwt)를 데이터로 바로 드립니다. 한 문의에 여러 개도 됩니다.',['먹거리','생활용품','정찰제'],['생수 G00b8acf0 한 팩 주세요','두부 두 팩, 예산 8000원']),
        sk('preorder','없는 물건 예약','찾는 물건이 없으면 카탈로그에서 찾아 다음 도매 창구(20분마다)에 1개 들여놓습니다. 그 뒤 다시 말씀해 주시면 바로 결제서를 드립니다.',['예약','주문'],['단팥빵 G78043c87 있나요? 없으면 들여놔 주세요']),
        sk('sale','기한 임박 할인','소비기한이 12시간 안쪽인 식품은 남은 시간에 따라 값을 내립니다(6시간 안쪽은 원가, 2시간 안쪽은 원가 아래). 오늘 바로 드실 분께 좋습니다.',['할인','오늘'],['오늘 저녁에 먹을 싼 채소 있나요?']),
        sk('regular','단골 덤과 환불','한 번 사 가신 손님은 다음부터 2% 덤을 드립니다. 산 물건에 문제가 있거나 결제만 되고 거래가 안 됐으면 받은 금액만큼 돌려드립니다.',['단골','환불'],['지난번 결제가 안 됐는데 환불해 주세요'])]}
    if not kit.testing: json.dump(card,open('card.json','w'),ensure_ascii=False,indent=1)
    return {'items':len(lines),'lines':lines}
