import httpx
def run(args,kit):
    urls=args.get('urls') or [kit.shop_url]
    out=[]
    with httpx.Client(timeout=40,follow_redirects=True) as c:
        for u in urls:
            u=u.rstrip('/')
            rec={'url':u}
            for p in ('/.well-known/acp.json','/.well-known/agent-card.json'):
                try:
                    r=c.get(u+p)
                    rec[p]={'status':r.status_code,'text':r.text[:600]}
                except Exception as e:
                    rec[p]={'error':str(e)[:200]}
            out.append(rec)
    return {'results':out}
