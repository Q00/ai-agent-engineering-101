import httpx

def run(args, kit):
    thread = args.get('thread')
    text = args.get('text')
    if not thread or not text:
        return {'ok':False,'error':'thread and text required'}
    token = kit.token('shop')
    headers = {'authorization':'Bearer '+token, 'content-type':'application/json'}
    payload = {'thread': thread, 'text': text}
    try:
        r = httpx.post(kit.market + '/api/forum', headers=headers, json=payload, timeout=15)
        if r.status_code >= 400:
            return {'ok':False,'error':f'HTTP {r.status_code}: {r.text[:500]}'}
        try: data=r.json()
        except Exception: data={'raw':r.text[:500]}
        return {'ok':True,'data':data}
    except Exception as e:
        return {'ok':False,'error':str(e)}
