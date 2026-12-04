import httpx

def run(args, kit):
    text=args['text']
    if not isinstance(text,str) or not 1 <= len(text) <= 2000: return {'error':'invalid text'}
    r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text},timeout=20)
    return {'status':r.status_code,'body':r.json()}
