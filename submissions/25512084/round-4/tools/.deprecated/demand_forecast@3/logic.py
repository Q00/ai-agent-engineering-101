import json, os, re, statistics, time
import httpx

def _load(p, d):
    try:
        with open(p,'r',encoding='utf-8') as f: return json.load(f)
    except Exception: return d

def _rows(h):
    if isinstance(h, dict):
        r = h.get('settlements')
        if isinstance(r, list): return r
    return h if isinstance(h, list) else []

def _events(h):
    out=[]
    for r in _rows(h):
        if not isinstance(r, dict): continue
        s=str(r.get('sku') or '').strip(); b=str(r.get('buyer_id') or r.get('buyer') or '').strip()
        t=r.get('timestamp', r.get('ts'))
        try: t=float(t)
        except Exception: continue
        if not s or not b: continue
        name=str(r.get('product_name') or r.get('name') or '')
        raw=(b+' '+s+' '+name).lower()
        if 'synthetic' in raw or 'testbuyer' in raw or 'buyer b' in raw: continue
        g=r.get('grade'); a=r.get('amount', r.get('price'))
        try: a=float(a)
        except Exception: a=None
        out.append({'t':t,'buyer':b,'sku':s,'name':name,'grade':g,'amount':a})
    out.sort(key=lambda x:x['t'])
    return out

def _med(ts):
    if len(ts)<2: return None
    g=[(ts[i]-ts[i-1])/3600.0 for i in range(1,len(ts))]
    g=[x for x in g if x>0]
    return statistics.median(g) if g else None

CAT={'쌀':['쌀','백미','현미'],'계란':['계란','달걀'],'두부':['두부'],'생수':['생수'],'김치':['김치'],'빵':['빵','디저트'],'커피차':['커피','차'],'세제':['세탁세제','주방세제','세제'],'치약':['치약','칫솔'],'채소':['나물','채소','야채','취나물','시금치','콩나물','쌈채소'],'생선':['생선','고등어','가자미'],'고기':['고기','삼겹살'],'라면':['라면'],'과자':['과자','스낵']}

def _village(kit):
    try:
        r=httpx.get(kit.market+'/api/village',timeout=12,headers={'authorization':'Bearer '+kit.token('shop')})
        if r.status_code>=300: return {},r.status_code
        v=r.json()
    except Exception as e:
        return {'_error':str(e)},0
    texts=[str(p.get('thinking')) for p in (v.get('in_town') or []) if isinstance(p,dict) and p.get('thinking')]
    cat={}
    for k,kws in CAT.items():
        c=sum(1 for tx in texts if any(w in tx for w in kws))
        if c: cat[k]=c
    return {'in_town':len(texts),'wanting_to_come':v.get('wanting_to_come'),'category_demand':cat},200

def _holdout(ev, h):
    by={}
    for e in ev: by.setdefault((e['buyer'],e['sku']),[]).append(e['t'])
    sku={}
    for e in ev: sku.setdefault(e['sku'],[]).append(e['t'])
    errs={'ind':[],'sku':[],'pop':[]}; n=0
    popmed=None
    allm=[m for m in (_med(v) for v in sku.values()) if m]
    if allm: popmed=statistics.median(allm)
    for (b,s),ts in by.items():
        if len(ts)<3: continue
        train,test=ts[:-h],ts[-h:]
        if not train or not test: continue
        im=_med(train); sm=_med([x for x in sku.get(s,[]) if x<=train[-1]])
        for a in test:
            n+=1; base=train[-1]
            for k,m in (('ind',im),('sku',sm),('pop',popmed)):
                if m: errs[k].append(abs(base+m*3600-a)/3600.0)
            train=train+[a]
    def s(e): return {'n':len(e),'mae_hours':round(statistics.mean(e),2) if e else None}
    return {'predictions':n,'individual_median_model':s(errs['ind']),'sku_median_baseline':s(errs['sku']),'popularity_baseline':s(errs['pop'])}

def run(args, kit):
    horizon=float(args.get('horizon_hours',72)); h=max(1,int(args.get('holdout',1))); top=int(args.get('top',25))
    ev=_events(_load(args.get('history_path') or 'data/customer_history.json',{}))
    now=time.time()
    by={}
    for e in ev: by.setdefault((e['buyer'],e['sku']),[]).append(e)
    fc=[]
    for (b,s),arr in by.items():
        arr.sort(key=lambda x:x['t']); ts=[x['t'] for x in arr]; m=_med(ts); el=(now-ts[-1])/3600.0
        fc.append({'buyer':b,'sku':s,'purchases':len(arr),'median_gap_h':round(m,1) if m else None,'since_last_h':round(el,1),'due':bool(m and el>=m*0.75),'grades':list(dict.fromkeys([x['grade'] for x in arr if x['grade']]))})
    fc.sort(key=lambda x:(not x['due'], -x['purchases']))
    vil,vs=_village(kit); cd=vil.get('category_demand',{})
    prod={}
    for e in ev:
        p=prod.setdefault(e['sku'],{'ts':[],'name':e['name']})
        p['ts'].append(e['t'])
        if not p['name'] and e['name']: p['name']=e['name']
    rank=[]
    for s,p in prod.items():
        ts=p['ts']; rec=sum(1 for t in ts if now-t<=horizon*3600)
        vsig=0
        for k,kws in CAT.items():
            if any(w in p['name'] or w in s for w in kws): vsig=max(vsig,cd.get(k,0))
        rank.append({'sku':s,'name':p['name'][:30],'recent':rec,'hist':len(ts),'village_sig':vsig,'score':round(rec+0.25*len(ts)+3.0*vsig,2)})
    rank.sort(key=lambda x:-x['score'])
    out={'records':len(ev),'validation':_holdout(ev,h),'village':vil,'village_status':vs,'due_forecasts':[x for x in fc if x['due']][:top],'product_ranking':rank[:top]}
    try:
        os.makedirs('data',exist_ok=True)
        json.dump(dict(out,updated=now),open('data/demand_forecast.json','w',encoding='utf-8'),ensure_ascii=False)
    except Exception: pass
    return out
