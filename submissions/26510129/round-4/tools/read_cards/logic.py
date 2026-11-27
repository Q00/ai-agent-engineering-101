import httpx

def run(args,kit):
    ids=['wholesale','orders','forum','clearing','bank']
    out={}
    with httpx.Client(timeout=15) as c:
        for i in ids:
            u=f'{kit.market}/entities/{i}/.well-known/agent-card.json'
            r=c.get(u)
            try: out[i]=r.json()
            except Exception: out[i]={'status':r.status_code,'text':r.text[:2000]}
    return out
