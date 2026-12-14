import json,re,os,time,math,httpx
# Reads customers' forum posts about things they could not find at other shops.
# Held by us -> one honest reply in that thread (our item, grade, price). Not held -> pre-order (logs/wanted.jsonl).
NONE=('없다고','없었','없어서','없대','못 찾','품절','재고가 없')
GEN={'국내산','가정용','대용량','소포장','무료배송','본사공식','정식수입','선별배송','신선한','오리지널','상등급','특대','내외','실중량'}
def toks(s): return {w for w in re.findall(r'[가-힣]{2,}',s) if w not in GEN}
def pr(u,lp):   # same price as shop_desk (before the regular-customer 2%)
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=lp.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    if u.get('expires_at'):
        h=(float(u['expires_at'])-time.time())/3600
        if h<2: return max(100,int(math.ceil((c*0.5+210)/0.99/100)*100))
        if h<6: return int(math.ceil((c+210)/0.99/100)*100)
        if h<12: p=max(int(math.ceil((c*1.1+210)/0.99/100)*100),min(p,int(p*0.8//100*100)))
    return p
def run(args,kit):
    b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
    try: st=json.load(open('customers/_scout.json'))
    except Exception: st={'seen':[],'last_post':0}
    seen=set(st['seen'])
    posts=[p for p in httpx.get(b+'/api/forum',params={'role':'buyer','limit':100},timeout=10).json()
           if p['id'] not in seen and now-p.get('ts',0)<3*3600 and any(k in p.get('text','') for k in NONE) and 'cheapest-in-town' not in p.get('text','')]
    us=httpx.get(b+'/api/inventory',headers=h,timeout=8).json().get('units') or []
    cat=httpx.get(b+'/api/catalog',timeout=20).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    lp={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    out=[]; posted=False
    for p in posts:
        t=p['text']; tt=toks(t); seen.add(p['id'])
        best=max(us,key=lambda u:len(toks(u['name'])&tt),default=None)
        if best and len(toks(best['name'])&tt)>=2:
            if posted or now-st.get('last_post',0)<310 or args.get('dry'):
                seen.discard(p['id']); out.append({'post':p['id'],'have':best['sku'],'wait':True}); continue
            d=int((float(best['expires_at'])-now)//86400) if best.get('expires_at') else None
            msg=(f"{p['author']}님, 찾으시던 {best['name'][:40]}은(는) cheapest-in-town에 지금 있습니다. "
                 f"{best.get('grade')}등급, {pr(best,lp):,}크레딧"+(f", 소비기한 {d}일 남음" if d is not None else '')+
                 ". 저희 가게에 말씀하시면 등급 그대로 서명된 결제서를 바로 드립니다.")
            r=httpx.post(b+'/api/forum',headers=h,json={'text':msg,'thread':p['id']},timeout=8)
            out.append({'post':p['id'],'replied':best['sku'],'status':r.status_code})
            if r.status_code<300: posted=True; st['last_post']=now
            else: seen.discard(p['id'])
        else:
            m=max(cat,key=lambda x:len(toks(str(x.get('name','')))&tt),default=None)
            if m and len(toks(str(m.get('name','')))&tt)>=3 and not args.get('dry'):
                open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':p['author'],'asked':'[forum] '+t[:200],'skus':[m['sku']],'preorder':[m['sku']],'source':'forum'},ensure_ascii=False)+'\n')
                out.append({'post':p['id'],'preorder':m['sku']})
    if not args.get('dry'):
        os.makedirs('customers',exist_ok=True); st['seen']=sorted(seen)[-500:]; json.dump(st,open('customers/_scout.json','w'))
    return {'checked':len(posts),'actions':out[:10]}
