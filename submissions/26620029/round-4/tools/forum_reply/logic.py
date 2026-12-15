import httpx

def run(args, kit):
    text = args.get('text')
    thread = args.get('thread')
    if not text or thread is None:
        return {'error':'text와 thread가 필요합니다'}
    r = httpx.post(kit.market + '/api/forum', json={'text':text,'thread':thread}, headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    try: body=r.json()
    except Exception: body={'raw':r.text}
    return {'status':r.status_code,'response':body}
