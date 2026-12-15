import json,time

def load(path):
    out=[]
    try:
        with open(path,encoding='utf-8') as f:
            for line in f:
                try:
                    x=json.loads(line)
                    if isinstance(x,dict): out.append(x)
                except Exception: pass
    except Exception: pass
    return out

def stamp(x):
    for k in ('ts','time','timestamp','created_at'):
        v=x.get(k)
        try:
            if isinstance(v,(int,float)): return float(v)
            if isinstance(v,str): return float(v)
        except Exception: pass
    return None

def run(args,kit):
    now=time.time(); rows=load('logs/react.jsonl')+load('logs/talk.jsonl'); sales=load('logs/sales_summary.json')
    def recent(n): return [x for x in rows if stamp(x) is not None and 0<=now-stamp(x)<=n]
    def tally(xs):
        c={}
        for x in xs:
            s=str(x.get('action',x.get('event',x.get('type','other')))).lower(); key='other'
            for q in ('scan','post','checkout','sale','reply','inbound','restock','error'):
                if q in s: key=q; break
            c[key]=c.get(key,0)+1
        return c
    def ev(xs):
        z=[]
        for x in xs:
            s=json.dumps(x,ensure_ascii=False).lower()
            if any(q in s for q in ('settled','settlement','confirmed_sale','sale_count')):
                z.append({k:x[k] for k in ('ts','time','settled','settlement','confirmed_sale','sale_count') if k in x})
        return z[-5:]
    return json.dumps({'recent_60m':tally(recent(3600)),'recent_120m':tally(recent(7200)),'sales_evidence':ev(sales[-100:]),'log_sale_evidence':ev(recent(7200))},ensure_ascii=False)[:1450]