import os, json, hashlib, math, time
import httpx

P='adaptive_price_policy.json'
LOCK=P+'.lock'
TMP=P+'.tmp'

def _get(path, kit):
    r=httpx.get(kit.market+path, timeout=20)
    r.raise_for_status()
    return r.json()

def _sha(b):
    return hashlib.sha256(b).hexdigest()

def _ceil_pct(x,p):
    return math.ceil(x*p/100)

def run(args, kit):
    if kit.testing:
        return {"state":"rejected","reason":"testing"}
    acquired=False
    try:
        try:
            fd=os.open(LOCK, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
            os.close(fd); acquired=True
        except FileExistsError:
            return {"state":"busy"}
        old=None
        try:
            with open(P,'rb') as f: old=json.loads(f.read())
        except Exception:
            old=None
        bounds=httpx.get(kit.market+'/api/price-bounds',timeout=20)
        bounds.raise_for_status(); bb=bounds.content; b=json.loads(bb)
        inv=_get('/api/inventory',kit)
        try:
            led=_get('/api/ledger',kit)
            fresh=True; err=None
        except Exception as e:
            led={}; fresh=False; err=type(e).__name__
        now=time.time()
        skus=b.get('skus',{}) if isinstance(b,dict) else {}
        unit=b.get('unit','credits') if isinstance(b,dict) else 'credits'
        rows=inv if isinstance(inv,list) else inv.get('items',[]) if isinstance(inv,dict) else []
        prices={}
        for row in rows:
            sku=row.get('sku');
            if not sku or sku not in skus or not row.get('unit'): continue
            cfg=skus[sku]
            costs=[]
            for k in ('all_in_cost_credits','cost_upper_bound_credits'):
                v=cfg.get(k)
                if isinstance(v,(int,float)) and not isinstance(v,bool): costs.append(float(v))
            if not costs: continue
            fee=cfg.get('seller_fee',b.get('seller_fee',{})) or {}
            pct=fee.get('percent_ceil',0); fixed=fee.get('fixed',0)
            lo=max(0, max(costs))
            floor=0
            while floor-pct*floor/100-fixed < lo: floor+=1
            ceiling=cfg.get('ceiling_credits', max(floor, int(math.ceil(lo*2+fixed+100))))
            price=min(int(ceiling),max(floor,int(math.ceil(floor*1.02))))
            prices[sku]={"price":price,"floor":floor,"basis":"fallback","unit":unit,"grade":row.get('grade'),"warranty_hours":row.get('offered_warranty_hours',0),"remaining_hours":row.get('remaining_hours'),"sample_n":0,"sample_seqs":[],"evidence_fetched_at":now}
        ledger={"cursor":led.get('cursor'),"head_hash":led.get('head_hash'),"fetched_at":now if fresh else (old or {}).get('ledger',{}).get('fetched_at'),"fresh":fresh,"gap":bool(led.get('gap',False)),"error":err}
        out={"schema":"adaptive-price-policy-v1","generated_at":now,"bounds_sha256":_sha(bb),"tool_sha256":_sha(open(__file__,'rb').read()),"ledger":ledger,"params":b.get('params',{}),"prices":prices}
        with open(TMP,'w',encoding='utf-8') as f:
            json.dump(out,f,ensure_ascii=False,separators=(',',':')); f.flush(); os.fsync(f.fileno())
        os.replace(TMP,P)
        return {"state":"updated","prices":prices,"ledger":ledger}
    except Exception as e:
        return {"state":"error","reason":type(e).__name__}
    finally:
        if acquired:
            try: os.unlink(LOCK)
            except FileNotFoundError: pass
