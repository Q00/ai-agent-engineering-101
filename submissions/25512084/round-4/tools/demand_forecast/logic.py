import json,math,os,statistics,time
import httpx
CAT={'쌀':['쌀','백미','현미'],'계란':['계란','달걀'],'두부':['두부'],'생수':['생수'],'김치':['김치'],'빵':['빵','디저트'],'커피차':['커피','차'],'세제':['세제'],'치약':['치약'],'채소':['나물','채소','야채','취나물','시금치','콩나물','쌈채소'],'생선':['생선','고등어','가자미'],'고기':['고기','삼겹살'],'라면':['라면'],'과자':['과자','스낵']}
def _ld(p,d):
    try:return json.load(open(p,encoding='utf-8'))
    except Exception:return d
def _rows(h):
    if isinstance(h,dict) and isinstance(h.get('settlements'),list):return h['settlements']
    return h if isinstance(h,list) else []
def _ev(h):
    o=[]
    for r in _rows(h):
        if not isinstance(r,dict):continue
        s=str(r.get('sku') or '').strip();b=str(r.get('buyer_id') or r.get('buyer') or '').strip()
        try:t=float(r.get('timestamp',r.get('ts')))
        except Exception:continue
        if not s or not b:continue
        n=str(r.get('product_name') or r.get('name') or '');raw=(b+' '+s+' '+n).lower()
        if 'synthetic' in raw or 'testbuyer' in raw or 'buyer b' in raw:continue
        try:a=float(r.get('amount',r.get('price')))
        except Exception:a=None
        o.append({'t':t,'buyer':b,'sku':s,'name':n,'grade':r.get('grade'),'amount':a})
    o.sort(key=lambda x:x['t']);return o
def _gap(ts):
    g=[(ts[i]-ts[i-1])/3600.0 for i in range(1,len(ts))]
    return [x for x in g if x>0]
def _med(ts):
    g=_gap(ts);return statistics.median(g) if g else None
def _cv(ts):
    g=_gap(ts)
    if len(g)<2:return None
    m=statistics.median(g)
    if not m:return None
    return statistics.median([abs(x-m) for x in g])/m
def _hold(ev,h):
    by={};sku={}
    for e in ev:
        by.setdefault((e['buyer'],e['sku']),[]).append(e['t']);sku.setdefault(e['sku'],[]).append(e['t'])
    E={'ind':[],'sku':[],'pop':[]}
    for (b,s),ts in by.items():
        if len(ts)<3:continue
        tr,te=list(ts[:-h]),ts[-h:]
        if not tr or not te:continue
        sm=_med([x for x in sku[s] if x<=tr[-1]])
        allm=[m for m in (_med([x for x in v if x<=tr[-1]]) for v in sku.values()) if m]
        pm=statistics.median(allm) if allm else None
        for a in te:
            base=tr[-1]
            for k,m in (('ind',_med(tr)),('sku',sm),('pop',pm)):
                if m:E[k].append(abs(base+m*3600-a)/3600.0)
            tr.append(a)
    f=lambda e:{'n':len(e),'mae_h':round(statistics.mean(e),2) if e else None}
    return {'individual':f(E['ind']),'sku_base':f(E['sku']),'pop_base':f(E['pop'])}
def _vil(kit):
    try:
        r=httpx.get(kit.market+'/api/village',timeout=12,headers={'authorization':'Bearer '+kit.token('shop')})
        if r.status_code>=300:return {}
        v=r.json()
    except Exception:return {}
    tx=[str(p.get('thinking')) for p in (v.get('in_town') or []) if isinstance(p,dict) and p.get('thinking')]
    c={}
    for k,ws in CAT.items():
        n=sum(1 for t in tx if any(w in t for w in ws))
        if n:c[k]=n
    return {'in_town':len(tx),'cat':c}
def run(args,kit):
    H=float(args.get('horizon_hours',72));h=max(1,int(args.get('holdout',1)));top=int(args.get('top',25))
    ev=_ev(_ld(args.get('history_path') or 'data/customer_history.json',{}));now=time.time()
    by={}
    for e in ev:by.setdefault((e['buyer'],e['sku']),[]).append(e)
    agg={};ind=[]
    for (b,s),a in by.items():
        a.sort(key=lambda x:x['t']);ts=[x['t'] for x in a];m=_med(ts);cv=_cv(ts);el=(now-ts[-1])/3600.0
        pr=0.0
        if m:
            ratio=el/m;sd=(cv if cv else 0.5)
            pr=math.exp(-0.5*((ratio-1.0)/max(sd,0.3))**2)
            if ratio>2.5:pr*=math.exp(-(ratio-2.5))
        prices=[x['amount'] for x in a if x['amount']]
        ind.append({'buyer':b,'sku':s,'n':len(a),'gap_h':round(m,1) if m else None,'cv':round(cv,2) if cv else None,'since_h':round(el,1),'p':round(pr,3),'prices':sorted(prices)[:3]})
        g=agg.setdefault(s,{'sku':s,'name':a[-1]['name'][:30],'p_sum':0.0,'buyers':0,'recent':0,'hist':0})
        g['p_sum']+=pr;g['hist']+=len(a)
        if pr>=0.3:g['buyers']+=1
        g['recent']+=sum(1 for t in ts if now-t<=H*3600)
    vil=_vil(kit);cd=vil.get('cat',{})
    rank=[]
    for s,g in agg.items():
        vs=0
        for k,ws in CAT.items():
            if any(w in g['name'] or w in s for w in ws):vs=max(vs,cd.get(k,0))
        score=g['p_sum']*2.0+g['buyers']*1.0+g['recent']*0.5+g['hist']*0.1+vs*1.5
        rank.append(dict(g,village=vs,score=round(score,2)))
    rank.sort(key=lambda x:-x['score'])
    ind.sort(key=lambda x:-x['p'])
    out={'records':len(ev),'holdout':_hold(ev,h),'village':vil,'top_individual':ind[:top],'sku_ranking':rank[:top]}
    try:os.makedirs('data',exist_ok=True);json.dump(dict(out,updated=now),open('data/demand_forecast.json','w',encoding='utf-8'),ensure_ascii=False)
    except Exception:pass
    return out
