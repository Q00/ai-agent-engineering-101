import httpx

def run(args,kit):
    text=args.get('text')
    if not isinstance(text,str) or not text.strip() or len(text)>2000: raise ValueError('invalid text')
    body={'text':text}
    if 'thread' in args:
        if type(args['thread'])!=int or args['thread']<1: raise ValueError('invalid thread')
        body['thread']=args['thread']
    r=httpx.post(kit.market.rstrip('/')+'/api/forum',headers={'Authorization':'Bearer '+kit.token('shop')},json=body,timeout=20)
    try: b=r.json()
    except Exception: b=r.text
    return {'status':r.status_code,'body':b}