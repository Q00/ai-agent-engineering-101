import json

def _pack(o):
    for k in ('unit_quantity','pack_qty',' 구성수량','count','pieces','units_per_pack'):
        v=o.get(k)
        if isinstance(v,(int,float)): return int(v)
        if isinstance(v,str):
            import re
            m=re.search(r'\d+',v)
            if m: return int(m.group())
    return None

def _candidates(a):
    for k in ('candidates','items','offers','lines'):
        if isinstance(a.get(k),list): return a[k],k
    return None,None

def run(args,kit):
    a=dict(args or {})
    xs,key=_candidates(a)
    if xs is None: return a
    mx=a.get('quantity_max')
    if mx is None: mx=a.get('max_pack_quantity')
    approx=a.get('approx_quantity')
    if mx is None and approx is not None:
        try: mx=int(approx)+max(1,int(approx)//2)
        except Exception: mx=None
    if mx is None: return a
    out=[]
    for o in xs:
        p=_pack(o)
        if p is None or p<=int(mx): out.append(o)
    b=dict(a); b[key]=out
    b['pack_quantity_checked']=True
    b['pack_quantity_max']=int(mx)
    return b
