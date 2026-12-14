import time, httpx

def run(args, kit):
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market.rstrip('/')+'/api/restock',headers=h,timeout=15)
    try: body=r.json()
    except Exception: body={'raw':r.text}
    x=body.get('result',body) if isinstance(body,dict) else {}
    if isinstance(x,dict) and isinstance(x.get('restock'),dict): x=x['restock']
    o=x.get('opens_at') if isinstance(x,dict) else None
    c=x.get('closes_at') if isinstance(x,dict) else None
    def f(v):
        try:
            v=float(v)
            return v/1000 if v>100000000000 else v
        except: return None
    o,c=f(o),f(c); now=time.time()
    opened=o is not None and c is not None and o<=now<=c
    return {'status':r.status_code,'is_open':opened,'opens_at':o,'closes_at':c,'next_window_seconds':0 if opened else (max(0,o-now) if o and o>now else None),'response':body}
