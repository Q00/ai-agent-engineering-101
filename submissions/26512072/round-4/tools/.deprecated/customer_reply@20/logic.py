import httpx,re,time,uuid,math

def human_time(seconds):
    s=max(0,int(seconds))
    d,s=divmod(s,86400); h,s=divmod(s,3600); m=s//60
    if d: return f'약 {d}일 남음'
    if h: return f'약 {h}시간 남음'
    return f'약 {max(1,m)}분 남음'

def run(args,kit):
    text=str(args.get('text') or '')
    low=text.lower()
    if any(x in low for x in ['환불','불량','고장','문제','취소','refund','complaint']): return {'defer':True}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status()
        now=time.time(); units=[u for u in r.json().get('units',[]) if str(u.get('grade','')).upper() in ('A','B','C') and (not u.get('expires_at') or float(u['expires_at'])>now)]
    except Exception:
        return {'reply':'TrueGrade Market(bjeon01): 재고를 잠시 확인할 수 없습니다.','state':'input_required'}
    aliases=[('계란','Gab7c8b3d'),('달걀','Gab7c8b3d'),('취나물','G159be1f8'),('총각김치','G02f9f99c'),('둥굴레차','G0746760c'),('시금치','G35745411'),('콩나물','Gdd41552f'),('쌈채소','G1f5bc355'),('고등어','G82c2dc86'),('연두부','Gd0204ca5'),('가자미','G0d8316fb'),('쌀','G3c4127d8'),('현미','G2b27288a')]
    requested=[]
    for word,sku in aliases:
        if word in low and sku not in requested: requested.append(sku)
    if not requested:
        for u in units:
            n=str(u.get('name') or '')
            if n and n in text and u.get('sku') not in requested: requested.append(u.get('sku'))
    hist=args.get('history') or []
    htext=str(hist)
    is_next='다음' in low.strip() or low.strip() in ('next','다음')
    if is_next and not requested:
        for word,sku in aliases:
            if word in htext and sku not in requested: requested.append(sku)
        if not requested:
            for u in units:
                if str(u.get('name') or '') in htext: requested.append(u.get('sku'))
    if not requested: return {'reply':'TrueGrade Market(bjeon01): 요청하신 식품은 현재 재고가 없습니다.','state':'input_required'}
    gm=re.search(r'([ABC])\\s*등급',text,re.I); wanted=gm.group(1).upper() if gm else None
    chosen=[]; lines=[]
    for sku in requested:
        allu=[u for u in units if u.get('sku')==sku]; matches=[u for u in allu if not wanted or str(u.get('grade','')).upper()==wanted]; pool=matches or allu
        if not pool: lines.append(sku+': 재고 없음'); continue
        u=sorted(pool,key=lambda x:({'A':0,'B':1,'C':2}.get(str(x.get('grade')).upper(),9),-float(x.get('expires_at') or 1e20)))[0]
        mid={'Gab7c8b3d':7490,'G159be1f8':2686,'G02f9f99c':8390,'G0746760c':3114,'G35745411':6270}.get(sku,round(float(u.get('list_price') or u.get('cost') or 1)*.68))
        grade=str(u.get('grade','')).upper(); p=round(mid*(0.75 if grade=='C' else 1.0)) if grade=='C' else mid
        rem=human_time(float(u['expires_at'])-now) if u.get('expires_at') else '기한 미확인'
        note='' if matches or not wanted else f' 요청 등급 대신 {grade}등급'
        lines.append(f"{u.get('name') or sku} — {grade}등급, {rem}, {p:,}원{note}"); chosen.append((sku,u,p))
    if not chosen: return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(lines),'state':'input_required'}
    idx=0
    if is_next:
        prev=None
        for sku,_ in aliases:
            pass
        for sku,u,p in chosen:
            if sku in htext: prev=sku
        if prev in requested: idx=min(len(chosen)-1,requested.index(prev)+1)
        elif len(chosen)>1: idx=1
    sku,u,p=chosen[idx]
    payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':0}
    return {'reply':'TrueGrade Market(bjeon01): '+'\\n'.join(lines)+'\\n'+str(u.get('name') or sku)+' 1개 결제서입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'input_required'}