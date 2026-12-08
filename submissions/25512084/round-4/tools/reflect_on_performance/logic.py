import json, time
from collections import Counter

def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None

def _records(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('records','events','log','items'):
            if isinstance(x.get(k),list): return x[k]
    return []

def _ts(r):
    if not isinstance(r,dict): return None
    for k in ('timestamp','ts','time','created_at','createdAt'):
        v=r.get(k)
        if isinstance(v,(int,float)): return float(v)
        if isinstance(v,str):
            try: return float(v)
            except Exception: pass
    return None

def _action(r):
    if not isinstance(r,dict): return None
    v=r.get('action',r.get('name'))
    return v if isinstance(v,str) else None

def _success(r):
    if not isinstance(r,dict): return None
    v=r.get('success',r.get('ok'))
    if isinstance(v,bool): return v
    z=r.get('result')
    if isinstance(z,dict) and isinstance(z.get('success'),bool): return z['success']
    return None

def run(args, kit):
    now=time.time(); out={}; by={3600:Counter(),7200:Counter()}
    posts={'successful':0,'blocked':0,'unknown':0}; checks={'issued':0,'delivered':0,'settled':0}
    errors=0; scans=0
    for fn in ('react.json','talk.json','sales.json'):
        for r in _records(_load(fn)):
            t=_ts(r); a=_action(r)
            if t is None or not a: continue
            age=now-t
            if age<0 or age>7200: continue
            for w in (3600,7200):
                if age<=w: by[w][a]+=1
            if a in ('inspect_market','market_snapshot','recent_market_activity','inspect_customer_activity'): scans+=1
            s=_success(r)
            if a in ('announce_stock','reply_buyer_thread','buyer_forum_sales','post_clearance_offer'):
                posts['successful' if s is True else 'blocked' if s is False else 'unknown']+=1
            if a in ('merchant_agent','clearance_checkout') and (s is True or (isinstance(r.get('result'),dict) and r['result'].get('jwt'))): checks['issued']+=1
            if a in ('delivery','deliver_checkout'): checks['delivered']+=1
            if a in ('settlement','settled','sale_settled'): checks['settled']+=1
            if s is False: errors+=1
    summary=_load('sales_summary.json')
    if isinstance(summary,dict):
        for k in ('total_sales','timestamp','current_balance_credits'):
            if k in summary: out[k]=summary[k]
    out.update({'actions_60m':dict(by[3600]),'actions_120m':dict(by[7200]),'top_actions_60m':by[3600].most_common(5),'top_actions_120m':by[7200].most_common(5),'posts':posts,'checkout':checks,'flags':{'repeated_scans':scans>=3,'duplicate_posts':False,'errors':errors>0},'sales_delta':'unknown'})
    return out
