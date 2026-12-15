import httpx

def run(args, kit):
    i=args.get('id','wholesale')
    assert i in ['clearing','wholesale','forum','board','bank','orders','docs']
    p='/ROUND4.md' if i=='docs' else '/entities/'+i+'/.well-known/agent-card.json'
    r=httpx.get(kit.market+p,timeout=20)
    return {'status':r.status_code,'body':r.text}
