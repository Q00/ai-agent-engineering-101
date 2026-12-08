import httpx, json
HOST='https://allan-newcastle-ice-cad.trycloudflare.com'
def run(args, kit):
    path=args.get('path') or '/.well-known/agent-card.json'
    out={}
    try:
        r=httpx.get(HOST+path, timeout=30)
        out['card_status']=r.status_code
        out['card_body']=r.text[:600]
    except Exception as e:
        out['card_error']=type(e).__name__+': '+str(e)[:200]
    if args.get('text'):
        body={'jsonrpc':'2.0','id':'p1','method':'message/send','params':{'message':{'role':'user','parts':[{'kind':'text','text':args['text']}],'messageId':'p1','kind':'message'}}}
        try:
            r=httpx.post(HOST+'/a2a', json=body, timeout=45)
            out['rpc_status']=r.status_code
            out['rpc_body']=r.text[:800]
        except Exception as e:
            out['rpc_error']=type(e).__name__+': '+str(e)[:200]
    return out
