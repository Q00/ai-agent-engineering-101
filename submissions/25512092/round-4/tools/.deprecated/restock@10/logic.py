import httpx,json,math,time
GROUPS=[('쌀',['쌀','rice']),('보리차',['보리차']),('커피',['커피','coffee']),('국수',['국수','라면','소면','칼국수']),('장류',['장류','된장','고추장','찌개']),('해조류',['해조류','김','미역']),('과자',['과자','스낵']),('계란',['계란','달걀','egg']),('빵',['빵']),('채소',['채소'])]
FRESH=('계란','빵','채소')
FIX={'/api/catalog':[{'sku':'S1','name':'쌀 10kg','category':'식품>곡물>쌀','list_price':30000,'kind':'food','shelf_hours':8000},{'sku':'S2','name':'계란 30구','category':'식품>계란','list_price':9000,'kind':'food','shelf_hours':200},{'sku':'S3','name':'카메다 우스야끼 새우 70g','category':'식품>기타 가공식품>과자','list_price':3000,'kind':'food','shelf_hours':4000},{'sku':'C1','name':'묵은 계란 C등급','category':'식품>계란','list_price':6000,'kind':'food','shelf_hours':100,'grade':'C'},{'sku':'N1','name':'베터리 건전지 CR1632 3V','category':'가전>건전지','list_price':1000,'kind':'goods','shelf_hours':0}],'/api/demand':{'items':[{'name':'카메다 우스야끼 새우 70g','count':5}]},'/api/inventory':{'restock':{'open':False,'opens_at':0,'closes_at':0},'units':[{'sku':'S3','cost':1733,'grade':'B'}]}}
def get(p,k):
    if getattr(k,'testing',False): return FIX.get(p,{})
    r=httpx.get(k.market+p,headers={'authorization':'Bearer '+k.token('shop')},timeout=20)
    try: return r.json()
    except Exception: return {}
def unwrap(v):
    if isinstance(v,dict):
        for z in ('result','data'):
            if isinstance(v.get(z),(dict,list)): return v[z]
    return v
def items(c):
    if isinstance(c,list): return c
    if isinstance(c,dict):
        for z in ('items','catalog','units'):
            if isinstance(c.get(z),list): return c[z]
    return []
def grp(x):
    if str(x.get('kind','')).lower()!='food': return None
    t=(str(x.get('category',''))+' '+str(x.get('name',''))).lower()
    for n,w in GROUPS:
        if any(q.lower() in t for q in w): return n
    return None
def baseline_of(sku,units):
    cs=[float(u['cost']) for u in units if u.get('sku')==sku and u.get('cost')]
    return sum(cs)/len(cs) if cs else None
def base_cost(x,units):
    b=baseline_of(x.get('sku'),units)
    if b: return b
    return float(x.get('list_price',0) or 0)*0.6
def qty_for(n,v):
    if n in FRESH: return 1 if v>=5000 else 2
    return min(8,max(3,math.ceil(10000/v)))
def window(inv):
    r=inv.get('restock',{}) if isinstance(inv,dict) else {}
    if not r.get('open') or not r.get('closes_at'): return 0
    return float(r['closes_at'])-time.time()
def plan(xs,dem,inv):
    ds=json.dumps(dem,ensure_ascii=False).lower()
    units=inv.get('units',[]) if isinstance(inv,dict) else []
    cand=[]
    for x in xs:
        n=grp(x)
        if not n or not x.get('sku'): continue
        if str(x.get('grade','')).upper()=='C': continue
        v=base_cost(x,units)
        if v<=0: continue
        boost=100 if (str(x.get('sku')).lower() in ds or str(x.get('name','')).lower() in ds) else 0
        cand.append((boost,n,x,qty_for(n,v),v))
    cand.sort(key=lambda z:(-z[0],z[4]))
    chosen=[];cnt={};total=0
    for boost,n,x,q,v in cand:
        est=round(q*v)
        if cnt.get(n,0)>=3 or total+est>300000: continue
        chosen.append({'sku':x.get('sku'),'name':x.get('name'),'category':n,'qty':q,'estimated':est})
        cnt[n]=cnt.get(n,0)+1; total+=est
        if len(chosen)==8: break
    return chosen,total
def buy(z,k,units):
    h={'authorization':'Bearer '+k.token('shop')}
    q=httpx.post(k.market+'/api/supply',json={'sku':z['sku'],'qty':z['qty']},headers=h,timeout=20)
    if q.status_code!=402: return {'sku':z['sku'],'status':q.status_code,'skipped':'no quote'}
    b=q.json(); quote=b.get('quote',b); p=quote.get('pay',quote)
    if str(quote.get('grade','')).upper()=='C': return {'sku':z['sku'],'skipped':'grade C'}
    cr=quote.get('total_credits')
    base=baseline_of(z['sku'],units)
    if cr is not None and base and float(cr)/z['qty']>1.3*base:
        return {'sku':z['sku'],'skipped':'surge','quote_credits':cr,'baseline':base}
    tx=k.pay(p['to'],int(p['wei']),'0x'+str(p.get('data','')).replace('0x',''),role='shop')
    d=httpx.post(k.market+'/api/supply',json={'quote':quote.get('quote',quote),'tx_hash':tx},headers=h,timeout=30)
    return {'sku':z['sku'],'status':d.status_code,'tx':tx}
def run(a,k):
    inv=unwrap(get('/api/inventory',k)); cat=unwrap(get('/api/catalog',k)); dem=unwrap(get('/api/demand',k))
    xs=items(cat)
    if not xs: return {'ok':False,'purchases':[],'total_estimated':0,'error':'catalog'}
    chosen,total=plan(xs,dem,inv)
    if not chosen: return {'ok':False,'purchases':[],'total_estimated':0,'error':'조건에 맞는 후보 없음'}
    if a.get('dry_run') or window(inv)<=0:
        return {'ok':True,'dry_run':True,'purchases':chosen,'total_estimated':total}
    units=inv.get('units',[]) if isinstance(inv,dict) else []
    out=[]
    for z in chosen:
        if window(unwrap(get('/api/inventory',k)))<30:
            out.append({'sku':z['sku'],'skipped':'window'}); break
        out.append(buy(z,k,units)); time.sleep(10)
    return {'ok':any(o.get('status',999)<300 for o in out),'purchases':out,'plan':chosen,'total_estimated':total}
