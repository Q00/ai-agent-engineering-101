import httpx

def run(args, kit):
    i=args.get('id','wholesale'); assert i in ['clearing','wholesale','forum','board','bank','orders','docs','chain','restock','catalog']
    p='/ROUND4.md' if i=='docs' else '/api/'+i if i in ['chain','restock','catalog'] else '/entities/'+i+'/.well-known/agent-card.json'
    r=httpx.get(kit.market+p,timeout=20); return {'status':r.status_code,'body':r.text}
