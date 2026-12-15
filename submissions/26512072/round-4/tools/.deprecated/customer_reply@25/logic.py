import httpx,re,time,uuid

def ht(x):
    x=max(0,int(x)); d,r=divmod(x,86400); h,r=divmod(r,3600); m=r//60
    if d:return f'약 {d}일 남음'
    if h:return f'약 {h}시간 남음'
    return f'약 {max(1,m)}분 남음'

def run(args,kit):
    text=str(args.get('text') or ''); low=text.lower()
    if any(w in low for w in ('환불','불량','고장','문제','취소','refund','complaint')): return {'defer':True}
    try:
        z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
        now=time.time(); units=[u for u in z.get('units',[]) if str(u.get('grade','')).upper() in 'ABC' and (not u.get('expires_at') or float(u['expires_at'])>now)]
    except Exception:
        return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
    al=[('계란','Gab7c8b3d'),('달걀','Gab7c8b3d'),('취나물','G159be1f8'),('총각김치','G02f9f99c'),('둥굴레차','G0746760c'),('시금치','G35745411'),('콩나물','Gdd41552f'),('쌈채소','G1f5bc355'),('고등어','G82c2dc86'),('연두부','Gd0204ca5'),('가자미','G0d8316fb'),('쌀','G3c4127d8'),('현미','G2b27288a')]
    req=[]
    for n,s in al:
        if n in low and s not in req:req.append(s)
    if not req:
        for u in units:
            if str(u.get('name') or '') in text and u.get('sku') not in req:req.append(u['sku'])
    hist=str(args.get('history') or ''); nxt=low.strip() in ('다음','next')
    if nxt and not req:
        for n,s in al:
            if n in hist.lower() and s not in req:req.append(s)
    if not req:return {'reply':'TrueGrade Market(bjeon01): 요청하신 식품은 현재 재고가 없습니다.','state':'input_required'}
    m=re.search(r'([ABC])\\s*등급',text,re.I); wanted=m.group(1).upper() if m else None
    mid={'Gab7c8b3d':{'A':9678,'B':7666,'C':5618},'G159be1f8':{'A':3060,'B':2541,'C':1574},'G02f9f99c':{'A':11034,'B':8390,'C':6568},'G35745411':{'A':7664,'B':6325,'C':4905},'G0746760c':{'A':3560,'B':2929}}
    chosen=[]; lines=[]
    for s in req:
        arr=[u for u in units if u.get('sku')==s]; mat=[u for u in arr if not wanted or str(u.get('grade','')).upper()==wanted]; pool=mat or arr
        if not pool: lines.append(s+': 재고 없음'); continue
        u=sorted(pool,key=lambda q:({'A':0,'B':1,'C':2}[str(q['grade']).upper()],-float(q.get('expires_at') or 1e20)))[0]
        g=str(u['grade']).upper(); rem=ht(float(u['expires_at'])-now) if u.get('expires_at') else '기한 미확인'
        base=mid.get(s,{}).get(g,round(float(u.get('list_price') or u.get('cost') or 1)*.68)); floor=round(float(u.get('cost') or 0)*1.01+210); urgent=u.get('expires_at') and float(u['expires_at'])-now<21600
        p=round(base*.97) if urgent else max(round(base*.97),floor)
        lines.append(f"{u.get('name') or s} — {g}등급, {rem}, {p:,}원"); chosen.append((s,u,p))
    if not chosen:return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(lines),'state':'input_required'}
    i=1 if nxt and len(chosen)>1 else 0; s,u,p=chosen[i]; g=str(u.get('grade') or '').upper()
    cert=dict(u.get('cert') or {}); cert['grade']=g
    payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':cert,'claim':g,'grade':g,'warranty_hours':0}
    return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(lines)+'\\n'+str(u.get('name') or s)+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}