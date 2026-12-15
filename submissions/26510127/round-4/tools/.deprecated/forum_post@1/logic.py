import httpx

def run(args, kit):
    text = args.get('text','')
    if not text or len(text) > 2000:
        return {'error':'text must be 1-2000 chars'}
    r = httpx.post(kit.market + '/api/forum/posts', headers={'authorization':'Bearer '+kit.token('shop')}, json={'author':kit.name,'text':text}, timeout=20)
    return {'status':r.status_code,'body':r.json() if r.headers.get('content-type','').startswith('application/json') else r.text}
