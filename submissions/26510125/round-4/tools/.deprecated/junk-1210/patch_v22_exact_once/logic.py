import httpx

def run(args, kit):
    base=kit.shop_url.rstrip('/')
    headers={"accept":"application/json"}
    candidates=[base+"/logic.py",base+"/api/logic.py",base+"/.well-known/logic.py"]
    text=None
    for u in candidates:
        try:
            r=httpx.get(u,headers=headers,timeout=20)
            if r.status_code==200 and r.text:
                text=r.text
                break
        except Exception:
            pass
    if text is None:
        return {"ok":False,"error":"logic.py unavailable"}
    lines=text.splitlines()
    if len(lines)!=93:
        return {"ok":False,"reason":"line_count","lines":len(lines)}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    if old not in lines:
        return {"ok":False,"reason":"target_missing_or_already_patched"}
    out='\n'.join(new if x==old else x for x in lines)+'\n'
    for u in [base+"/logic.py",base+"/api/logic.py"]:
        try:
            r=httpx.put(u,content=out,headers={"content-type":"text/plain"},timeout=30)
            if r.status_code<300:
                return {"ok":True,"lines":93,"changed":1}
        except Exception:
            pass
    return {"ok":False,"error":"write failed"}
