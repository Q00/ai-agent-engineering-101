import httpx

def run(args, kit):
    ids=['orders','clearing','wholesale','forum','board','bank','model']
    out={}
    for i in ids:
        u=f'{kit.market}/entities/{i}/.well-known/agent-card.json'
        r=httpx.get(u,timeout=10)
        try: body=r.json()
        except Exception: body=r.text
        out[i]={'status':r.status_code,'card':body}
    return out
