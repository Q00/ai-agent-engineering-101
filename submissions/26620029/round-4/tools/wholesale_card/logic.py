import httpx

def run(args,kit):
    u=kit.market+'/entities/wholesale/.well-known/agent-card.json'
    r=httpx.get(u,timeout=20)
    return {'status':r.status_code,'text':r.text}
