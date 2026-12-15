import httpx,json,uuid
def run(args,kit):
    base=(args.get('url') or kit.shop_url or '').rstrip('/')
    text=args.get('text') or '백미 2kg 있어요? 가격과 등급 알려주세요.'
    out={'base':base}
    with httpx.Client(timeout=45,follow_redirects=True) as c:
        try:
            r=c.get(base+'/.well-known/agent-card.json')
            out['card_status']=r.status_code
            try:
                j=r.json();out['card']={'name':j.get('name'),'url':j.get('url'),'skills':[s.get('id') for s in (j.get('skills') or [])]}
            except Exception:
                out['card_text']=r.text[:300]
        except Exception as e:
            out['card_error']=str(e)
        body={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'message':{'role':'user','messageId':str(uuid.uuid4()),'parts':[{'kind':'text','text':text}]}}}
        try:
            r=c.post(base+'/',json=body)
            out['rpc_status']=r.status_code
            out['rpc_text']=r.text[:1500]
        except Exception as e:
            out['rpc_error']=str(e)
    return out
