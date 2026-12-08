import httpx
HOST='https://allan-newcastle-ice-cad.trycloudflare.com'
def _post(path, text):
    body={'jsonrpc':'2.0','id':'p1','method':'message/send','params':{'message':{'role':'user','parts':[{'kind':'text','text':text}],'messageId':'p1','kind':'message'}}}
    try:
        r=httpx.post(HOST+path, json=body, timeout=45)
        return {'status':r.status_code,'body':r.text[:700]}
    except Exception as e:
        return {'error':type(e).__name__+': '+str(e)[:150]}
def run(args, kit):
    out={}
    try:
        r=httpx.get(HOST+'/.well-known/agent-card.json', timeout=30)
        import json
        try:
            c=r.json(); out['card_keys']=list(c.keys()); out['card_url']=c.get('url'); out['interfaces']=c.get('interfaces') or c.get('endpoints')
        except Exception:
            out['card_status']=r.status_code
    except Exception as e:
        out['card_error']=type(e).__name__+str(e)[:120]
    text=args.get('text') or '휴지 있나요? 하나 살게요'
    paths=[args['path']] if args.get('path') else ['/','/a2a','/message']
    out['posts']={p:_post(p,text) for p in paths}
    return out
