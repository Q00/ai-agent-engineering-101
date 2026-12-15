import httpx

def run(args, kit):
    urls = {
        'directory': kit.market+'/.well-known/agent-card.json',
        'round4': kit.market+'/ROUND4.md',
        'orders': kit.market+'/entities/orders/.well-known/agent-card.json',
        'clearing': kit.market+'/entities/clearing/.well-known/agent-card.json',
        'wholesale': kit.market+'/entities/wholesale/.well-known/agent-card.json',
        'forum': kit.market+'/entities/forum/.well-known/agent-card.json',
        'board': kit.market+'/entities/board/.well-known/agent-card.json',
        'bank': kit.market+'/entities/bank/.well-known/agent-card.json',
        'model': kit.market+'/entities/model/.well-known/agent-card.json'
    }
    out={}
    with httpx.Client(timeout=20) as c:
        for k,u in urls.items():
            r=c.get(u)
            out[k]={'status':r.status_code,'body':r.text[:20000]}
    return out
