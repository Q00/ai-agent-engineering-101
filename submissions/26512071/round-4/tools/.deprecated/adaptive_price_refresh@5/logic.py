import os, json, time, hashlib, statistics
import httpx


def _load(path):
    with open(path,'rb') as f:
        raw=f.read()
    return json.loads(raw), raw

def _atomic(path, obj):
    tmp=path+'.tmp'
    with open(tmp,'w',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,separators=(',',':'),sort_keys=True)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

def _sha(raw): return hashlib.sha256(raw).hexdigest()

def run(args, kit):
    if kit.testing:
        return {'state':'rejected','reason':'testing'}
    lock='adaptive_price_cache.json.lock'
    fd=None
    try:
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        bounds,braw=_load('adaptive_price_bounds.json')
        skus=bounds.get('skus')
        if not isinstance(skus,dict): return {'state':'rejected','reason':'invalid_bounds'}
        cache={}
        try: cache,_=_load('adaptive_price_cache.json')
        except FileNotFoundError: cache={'cursor':0,'last_hash':None,'settles':[]}
        cursor=cache.get('cursor',0); last=cache.get('last_hash')
        if not isinstance(cursor,int): return {'state':'rejected','reason':'invalid_cache'}
        ledger=bounds.get('ledger',{})
        url=ledger.get('url'); page=int(ledger.get('page_limit',100)); pages=int(ledger.get('max_pages_per_refresh',7))
        if not isinstance(url,str) or page<1 or pages<1: return {'state':'rejected','reason':'invalid_bounds'}
        rows=list(cache.get('settles',[])); fetched=0; gap=False
        for _ in range(pages):
            r=httpx.get(url,params={'after':cursor,'limit':page},timeout=30)
            r.raise_for_status(); body=r.json()
            data=body.get('data',body) if isinstance(body,dict) else body
            if not isinstance(data,list) or not data: break
            for x in data:
                if not isinstance(x,dict) or x.get('kind')!='settle': continue
                seq=x.get('seq')
                if seq!=cursor+1 or (last is not None and x.get('prev')!=last):
                    gap=True; break
                d=x.get('data',{})
                if not isinstance(d,dict): gap=True; break
                row={'seq':seq,'hash':x.get('hash'),'prev':x.get('prev'),'sku':d.get('sku'),'grade':d.get('grade'),'amount':d.get('amount'),'warranty_hours':d.get('warranty_hours'),'expires_at':d.get('expires_at'),'shop':d.get('shop'),'round':x.get('round'),'ts':float(x.get('ts'))}
                rows.append(row); cursor=seq; last=x.get('hash'); fetched+=1
            if gap or len(data)<page: break
        if gap:
            return {'state':'hold','reason':'ledger_gap','cursor':cursor}
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
        inv.raise_for_status(); inventory=inv.json()
        now=time.time(); policies={}
        for sku,cfg in skus.items():
            vals=[]
            for x in rows:
                if x.get('sku')!=sku: continue
                if x.get('expires_at') is not None and float(x['expires_at'])<=now: continue
                try: vals.append(float(x['amount']))
                except: pass
            floor=float(cfg.get('floor',0)); fallback=float(cfg.get('fallback',floor))
            if vals:
                vals.sort(); q=vals[max(0,int((len(vals)-1)*.25))]; med=statistics.median(vals)
                price=max(floor,med)
            else: q=med=None; price=fallback
            policies[sku]={'floor':floor,'fallback':fallback,'lower_quartile':q,'median':med,'price':price,'samples':len(vals),'stale':not bool(vals),'updated_at':now}
        newcache={'cursor':cursor,'last_hash':last,'settles':rows[-5000:],'evidence_fetched_at':now}
        _atomic('adaptive_price_cache.json',newcache)
        policy={'schema':'adaptive-price-policy-v1','as_of':now,'policies':policies,'tool_sha256':hashlib.sha256(open(__file__,'rb').read()).hexdigest(),'bounds_sha256':_sha(braw)}
        _atomic('adaptive_price_policy.json',policy)
        return {'state':'ok','policy':policies,'cursor':cursor,'fetched':fetched,'inventory_units':len(inventory.get('units',inventory if isinstance(inventory,list) else []))}
    except FileExistsError:
        return {'state':'hold','reason':'busy'}
    except Exception as e:
        return {'state':'rejected','reason':'error','detail':type(e).__name__}
    finally:
        if fd is not None:
            os.close(fd)
            try: os.unlink(lock)
            except FileNotFoundError: pass
