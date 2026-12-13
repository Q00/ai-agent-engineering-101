import httpx

def run(a,kit):
    out={}
    with httpx.Client(timeout=8, follow_redirects=False) as c:
        for p in ['/.well-known/agent-card.json','/.well-known/acp.json','/r4-checkout/1']:
            r=c.get(kit.shop_url.rstrip('/')+p)
            try: body=r.json()
            except Exception: body=r.text[:1000]
            out[p]={'status':r.status_code,'body':body}
    return out
