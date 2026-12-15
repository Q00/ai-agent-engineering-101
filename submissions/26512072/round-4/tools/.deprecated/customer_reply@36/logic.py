import httpx,re,time,uuid,json,statistics

def history_parts(h):
    if isinstance(h,list):
        them=[]; you=[]
        for x in h:
            if not isinstance(x,dict): continue
            if 'them' in x: them.append(str(x.get('them') or ''))
            if 'you' in x: you.append(x)
            role=str(x.get('role') or '').lower()
            if role in ('user','customer','buyer'): them.append(str(x.get('content') or x.get('text') or ''))
            if role in ('assistant','shop','agent'): you.append(x)
        return ' '.join(them),you
    try:return history_parts(json.loads(str(h or '')))
    except Exception:return str(h or ''),[]

def run(args,kit):
    t=str(args.get('text') or ''); l=t.lower()
    if any(x in l for x in ['환불','불량','고장','문제','취소','refund','complaint']): return {'defer':True}
    try:
        z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=3).json(); now=time.time()
        us=[u for u in z.get('units',[]) if str(u.get('grade','')).upper() in 'ABC' and (not u.get('expires_at') or float(u['expires_at'])>now)]
    except Exception:return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
    al={'햅쌀 5kg':'G0467ce40','쌀 5kg':'G08f8a849','5키로':'G08f8a849','2kg':'G3c4127d8','쌀':'G08f8a849','계란':'Gab7c8b3d','달걀':'Gab7c8b3d','취나물':'G159be1f8','총각김치':'G02f9f99c','시금치':'G35745411','둥굴레차':'G0746760c','생수':'G00b8acf0','물':'G00b8acf0','휴지':'Ge7c7a1f6','티슈':'Ge7c7a1f6','크리넥스':'Ge7c7a1f6','현미':'G2b27288a','칼국수':'G180066f2','커피':'G00c60e91'}
    pr={'G08f8a849':(18236,17363,15500),'G0467ce40':(18900,15900,13500),'Ge7c7a1f6':(19900,14500,11000),'G3c4127d8':(5700,4400,3400)}
    nxt=l.strip() in ('다음','next'); src,_=history_parts(args.get('history')) if nxt else (l,[]); req=[]
    if '햅쌀' in src and '5kg' in src: req.append('G0467ce40')
    elif '2kg' in src: req.append('G3c4127d8')
    elif any(x in src for x in ('쌀 5kg','5키로')) or ('쌀' in src and '2kg' not in src): req.append('G08f8a849')
    for m in re.finditer('|'.join(map(re.escape,sorted(al,key=len,reverse=True))),src):
        sku=al[m.group()]
        if sku not in req and not (sku=='G08f8a849' and '햅쌀' in src): req.append(sku)
    try:
        ld=httpx.get(kit.market+'/api/ledger?after=-500',headers={'authorization':'Bearer '+kit.token('shop')},timeout=3).json()
        rows=ld if isinstance(ld,list) else ld.get('entries',ld.get('ledger',[]))
    except Exception: rows=[]
    def price(sku,g,u):
        vals=[]
        for e in rows:
            if e.get('kind')!='settle': continue
            d=e.get('data') or {}
            if d.get('sku')!=sku or str(d.get('grade','')).upper()!=g: continue
            try: vals.append(float(d.get('amount')))
            except: pass
        p=round(statistics.median(vals)*.98) if len(vals)>=3 else (pr.get(sku,(0,0,0))[ord(g)-65] or round(float(u.get('list_price') or u.get('cost') or 1)*({'A':.68,'B':.58,'C':.45}[g])))
        if g in ('A','B') and float(u.get('expires_at') or now+172800)-now>86400:
            try:p=max(p,round(float(u.get('cost',0))*1.01+210+500))
            except:pass
        return p
    ch=[]; lines=[]
    for sku in req:
        q=[u for u in us if u.get('sku')==sku]
        if not q: continue
        u=sorted(q,key=lambda x:({'A':0,'B':1,'C':2}[str(x['grade']).upper()],-float(x.get('expires_at') or 1e20)))[0]; g=str(u['grade']).upper(); mins=max(1,int((float(u.get('expires_at',now+3600))-now)/60)); rem=f'약 {mins//1440}일' if mins>=1440 else f'약 {mins//60}시간' if mins>=60 else f'약 {mins}분'; p=price(sku,g,u); lines.append(f"{u.get('name') or sku} — {g}등급, {rem} 남음, {p:,}원"); ch.append((sku,u,p))
    if not ch:return {'reply':'TrueGrade Market(bjeon01): 요청하신 식품은 현재 재고가 없습니다.','state':'input_required'}
    _,you=history_parts(args.get('history')); issued=sum(1 for x in you if isinstance(x,dict) and isinstance(x.get('data'),dict) and x['data'].get('checkout_jwt')); i=min(issued,len(ch)-1) if nxt else 0; sku,u,p=ch[i]
    payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'claim':str(u.get('grade') or '').upper(),'warranty_hours':0}
    return {'reply':'TrueGrade Market(bjeon01): '+'\n'.join(lines)+'\n'+str(u.get('name') or sku)+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}