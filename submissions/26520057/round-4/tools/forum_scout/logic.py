import json,re,os,time,math,httpx
# Reads customers' forum posts about things they could not find at other shops.
# Held by us -> one honest reply in that thread (our item, grade, price). Not held -> pre-order (logs/wanted.jsonl).
KW={'G08f8a849':['쌀','새청무'],'G159be1f8':['취나물'],'G0746760c':['둥굴레'],'G5e1cf31d':['그릭요거트','요거트'],'Ge7c7a1f6':['크리넥스','휴지','티슈'],'G0458707b':['드립백','쟈뎅'],'G010b96aa':['고구마스틱'],'G072229cb':['닭가슴살'],'Gab7c8b3d':['계란','달걀'],'Ga3ccc1d0':['순살치킨','맘스터치'],'G51cdde1a':['청소포'],'G00b8acf0':['생수','몽베스트'],'G6e208aec':['삼겹살'],'G31c40343':['멸치'],'G180066f2':['칼국수'],'G8165655f':['원두', '케냐'],'G65142db1':['된장', '청국장', '강된장'],'Gb65279d2':['보리차','옥수수차']}   # same as shop_desk KW; policy_check compares them
XKW={'G62e663e3':['토장'],'G6d1c997b':['재래식된장','해찬들'],'G0467ce40':['씻어나온쌀'],'G30c56a87':['메뚜기쌀'],'G9579929b':['퓨어블랙'],'G356cfd8a':['율무'],'G3314c8d9':['아르벨라','보라티알'],'G00200492':['고추장']}   # 다나 12-03: old food on the shelf, by its own distinctive word (not restocked)
NONE=('없다고','없었','없어서','없대','못 찾','품절','재고가 없','없다네','없다니','없네','없더라')   # 다나 12-03 ('없고'/'없음' left out: '보증은 없고' is not a missing item): '없다네요' (11 of 100 posts) was missed
GEN={'국내산','가정용','대용량','소포장','무료배송','본사공식','정식수입','선별배송','신선한','오리지널','상등급','특대','내외','실중량'}
JOSA=('으로','에서','이랑','이나','하고','을','를','은','는','이','가','도','나','의','로','과','와','랑')
NOISE={'오늘','어제','아까','에서','안팎','조리된','찾았는데','찾았어요','찾다가','알아봤어요','둘다','모두','전부','가게','재고','상품','물건','신선','정도','하나','한개','같은','등급','기한','남음','남은','가격','안내','결제','결제서','서명','서명된','독점','지금','판매','가능','가능한','실제','개입','손질','단위','품목','종류','원이라고','주문서','새로','따로','각각','확인','소비기한','시간','예약','뒤에','인증','에는','개를','결제서까지','받았지만','요청한','조건'}
def toks(s):
    out=set()
    for w in re.findall(r'[가-힣]{2,}',s):
        for j in JOSA:
            if w.endswith(j) and len(w)-len(j)>=2: w=w[:-len(j)]; break
        if w not in GEN and w not in NOISE and not w.endswith(('는데','어요','다고','니다','했고','해서')): out.add(w)
    return out
def score(name,tt): return sum(w in name for w in tt)
def lacked(t):   # only the words before "없..." in the same clause: what they could NOT find, not what they bought
    out=[]
    for c in re.split(r'[.!?\n]',t):
        k=min([c.find(x) for x in NONE if x in c] or [-1])
        if k>0: out.append(c[:k])
    return ' '.join(out)
def _mk():   # read-only: shop_desk keeps customers/_market.json fresh
    try:
        by={}
        for r in json.load(open('customers/_market.json')).get('rows',[]):
            if r[0]>time.time()-12*3600: by.setdefault(r[1],[]).append(r[2])
        return {s:(sorted(v)[len(v)//2],len(v)) for s,v in by.items()}
    except Exception: return {}
_MK={}
_P={}
def pr(u,lp):   # 다나 12-03: shop_desk's own quote when fresh (김영채 was told 4,800 on the forum, 8,000 at the desk)
    v=_P.get(u.get('unit'))
    return int(v) if v else _pr0(u,lp)
def _pr0(u,lp):   # same rule as shop_desk (before the regular-customer 2%)
    c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/0.99/100)*100); fl=int(math.ceil((c*1.03+210)/0.99/100)*100)
    l=lp.get(u.get('sku'))
    if l: p=max(fl,min(p,int(l*0.69//100*100)))
    mk=_MK.get(u.get('sku'))
    if mk and mk[1]>=3: p=max(fl,min(p,int(mk[0]*0.95//100*100)))
    # 다나 11-30: near-cost clearance only for stock bought before the best-seller restock (same rule as shop_desk)
    if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221: p=min(p,int(math.ceil((c*1.02+210)/0.99/100)*100))
    try:   # 다나 11-27: on the shelf 24 h+ without selling -> 60% of cost (stock left at the end is worth nothing)
        if time.time()-float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or time.time())>24*3600: p=min(p,int(math.ceil((c*(0.6 if float(((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or 0)<1795995221 else 1.02)+210)/0.99/100)*100))   # 다나 12-03: same as shop_desk - 60% only for the old stock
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
    b=kit.market; h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
    try: st=json.load(open('customers/_scout.json'))
    except Exception: st={'seen':[],'last_post':0}
    seen=set(st['seen'])
    posts=[p for p in httpx.get(b+'/api/forum',params={'role':'buyer','limit':100},timeout=10).json()
           if p['id'] not in seen and now-p.get('ts',0)<3*3600 and any(k in p.get('text','') for k in NONE) and 'cheapest-in-town' not in p.get('text','')]
    us=httpx.get(b+'/api/inventory',headers=h,timeout=8).json().get('units') or []
    try:
        _d=json.load(open('customers/_prices.json')); _P.clear(); _P.update(_d['p'] if time.time()-_d['ts']<1800 else {})
    except Exception: pass
    cat=httpx.get(b+'/api/catalog',timeout=20).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    lp={x['sku']:float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    out=[]; posted=False
    for p in posts:
        t=p['text']; tt=toks(lacked(t)); seen.add(p['id'])
        fresh=[u for u in us if not u.get('expires_at') or float(u['expires_at'])-now>6*3600]
        lt=lacked(t); fresh=[u for u in fresh if any(w in lt for w in KW.get(u['sku'],[])+XKW.get(u['sku'],[]))]   # 다나 12-03: only items we restock, named by their own word (a toothbrush holder went to people who wanted toothpaste)   # never point a customer at food that expires before they arrive
        best=max(fresh,key=lambda u:score(u['name'],tt),default=None); bs=score(best['name'],tt) if best else 0
        m=max((x for x in cat if 0<float(x.get('list_price') or 0)<=50000),key=lambda x:score(str(x.get('name','')),tt),default=None); ms=score(str(m.get('name','')),tt) if m else 0
        if bs>=1 and bs>=ms:   # what we hold is as close to their words as anything in the catalog
            try: pl=json.load(open('customers/_post.json')).get('last',0)
            except Exception: pl=0
            if posted or now-st.get('last_post',0)<310 or args.get('dry') or now-pl>=600 or now-pl<310:   # forum_post goes first when due (one post per 300 s per account)
                seen.discard(p['id']); out.append({'post':p['id'],'have':best['sku'],'wait':True}); continue
            hl=(float(best['expires_at'])-now)/3600 if best.get('expires_at') else None
            d=(f"{int(hl//24)}일" if hl>=24 else f"{int(hl)}시간") if hl is not None else None
            msg=(f"{p['author']}님, 찾으시던 {best['name'][:40]}은(는) cheapest-in-town에 지금 있습니다. "
                 f"{best.get('grade')}등급, {pr(best,lp):,}크레딧"+(f", 소비기한 {d} 남음" if d is not None else '')+
                 ". 저희 가게에 말씀하시면 등급 그대로 서명된 결제서를 바로 드립니다.")
            r=httpx.post(b+'/api/forum',headers=h,json={'text':msg,'thread':p['id']},timeout=8)
            out.append({'post':p['id'],'replied':best['sku'],'status':r.status_code})
            if r.status_code<300: posted=True; st['last_post']=now
            else: seen.discard(p['id'])
        else:
            if False and ms>=2 and not args.get('dry'):   # 다나 11-25 21:30: forum wants are not orders to us; buying them only piled up stock
                open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':p['author'],'asked':'[forum] '+t[:200],'skus':[m['sku']],'preorder':[m['sku']],'source':'forum'},ensure_ascii=False)+'\n')
                out.append({'post':p['id'],'preorder':m['sku']})
    if not args.get('dry'):
        os.makedirs('customers',exist_ok=True); st['seen']=sorted(seen)[-500:]; json.dump(st,open('customers/_scout.json','w'))
    return {'checked':len(posts),'actions':out[:10]}
