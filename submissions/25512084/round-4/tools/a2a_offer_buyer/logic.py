import json,os,uuid,httpx

def _find_url(cd):
    for key in ('supportedInterfaces','interfaces'):
        for i in cd.get(key) or []:
            if isinstance(i,dict) and i.get('url'):
                return i['url']
    a=cd.get('a2a')
    if isinstance(a,dict):
        return a.get('url') or a.get('endpoint')
    if isinstance(a,str):
        return a
    return cd.get('url')

def run(args,kit):
    card=args.get('card_url') or 'https://market.ourolabs.ai/agents/ipad/.well-known/agent-card.json'
    text=args.get('text') or ''
    if not text.strip(): return {'ok':False,'error':'text required'}
    path='data/a2a_offers.jsonl'
    sent=[]
    if os.path.exists(path):
        for line in open(path,encoding='utf-8'):
            try: sent.append(json.loads(line))
            except Exception: pass
    if not args.get('force') and any(s.get('card')==card and s.get('text')==text for s in sent):
        return {'ok':False,'skipped':'duplicate'}
    with httpx.Client(timeout=30,follow_redirects=True) as c:
        r=c.get(card); r.raise_for_status(); cd=r.json()
        url=_find_url(cd)
        if not url: return {'ok':False,'error':'no interface url','card':cd}
        payload={'jsonrpc':'2.0','id':str(uuid.uuid4()),'method':'message/send','params':{'message':{'kind':'message','role':'user','messageId':str(uuid.uuid4()),'parts':[{'kind':'text','text':text}]}}}
        rr=c.post(url,json=payload)
        out={'ok':rr.status_code==200,'status':rr.status_code,'url':url,'body':rr.text[:1500]}
    if out['ok']:
        with open(path,'a',encoding='utf-8') as f:
            f.write(json.dumps({'card':card,'text':text},ensure_ascii=False)+'\n')
    return out
