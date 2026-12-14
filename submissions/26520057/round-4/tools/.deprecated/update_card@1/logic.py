import json,math,time,httpx
# ponytail: pricing copied from shop_desk v66 pr(); re-sync if 다나 changes it
def pr(u,LP):
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=LP.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    if u.get('expires_at'):
        h=(float(u['expires_at'])-time.time())/3600
        if h<2: return max(100,int(math.ceil((c*0.5+210)/0.99/100)*100))
        if h<6: return int(math.ceil((c+210)/0.99/100)*100)
        if h<12: p=max(int(math.ceil((c*1.1+210)/0.99/100)*100),min(p,int(p*0.8//100*100)))
    return p
def run(args,kit):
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
    lines=[]
    for s,g in sorted(by.items(),key=lambda kv:kv[1][0]['name']):
        g.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-float(u.get('expires_at') or 9e12)))
        u=g[0]; gr='/'.join(sorted({x.get('grade') or '?' for x in g}))
        e=u.get('expires_at'); life=(f"소비기한 {max(0,(float(e)-now)/3600):.0f}시간 남음" if e else '장기보관')
        lines.append(f"{u['name'][:30]} | {s} | {pr(u,LP):,}크레딧 | {gr}등급 | {life} | {len(g)}개")
    desc=('동네 가게 cheapest-in-town. 정찰제: 처음부터 같은 값을 부릅니다. 단골손님께는 2% 덤. 문제가 생기면 환불해 드립니다.\n지금 있는 물건:\n'+'\n'.join(lines))
    card={'name':'cheapest-in-town','description':desc,'version':'1.0','skills':[{'id':'buy','name':'물건 사기','description':'찾는 상품(SKU)과 개수, 예산을 말씀해 주시면 등급·소비기한·값을 알려 드리고 서명된 결제서(checkout_jwt)를 보내 드립니다.','tags':['먹거리','생활용품','정찰제'],'examples':['생수 G00b8acf0 한 팩 주세요']}]}
    if not kit.testing: json.dump(card,open('card.json','w'),ensure_ascii=False,indent=1)
    return {'items':len(lines),'lines':lines}
