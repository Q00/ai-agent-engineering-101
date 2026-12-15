import json
import re

import httpx

BASE = 'https://market.ourolabs.ai'
ENTITIES = {'directory', 'orders', 'clearing', 'wholesale', 'forum', 'board', 'bank', 'model', 'docs'}
LIMIT = 262144


def lookup(args, client):
    entity, offset, find = args.get('entity','directory'), args.get('offset',0), args.get('find')
    if not isinstance(entity,str) or entity not in ENTITIES or type(offset) is not int or offset < 0 or (find is not None and (not isinstance(find,str) or not 1 <= len(find.strip()) <= 100)):
        return {'ok':False,'error':'invalid_arguments'}
    path = '/ROUND4.md' if entity == 'docs' else ('' if entity == 'directory' else '/entities/' + entity) + '/.well-known/agent-card.json'
    try:
        with client.stream('GET', BASE + path, headers={'Accept':'text/plain, text/markdown' if entity == 'docs' else 'application/json','Accept-Encoding':'identity'}) as r:
            if r.status_code != 200:
                return {'ok':False,'error':'http_error','status':r.status_code}
            if r.headers.get('content-encoding','identity').lower() != 'identity':
                return {'ok':False,'error':'unexpected_encoding'}
            raw = bytearray()
            for chunk in r.iter_bytes():
                if len(raw) + len(chunk) > LIMIT:
                    return {'ok':False,'error':'document_too_large'}
                raw.extend(chunk)
        if entity == 'docs':
            text = raw.decode('utf-8-sig')
        else:
            card = json.loads(raw)
            if not isinstance(card,dict):
                return {'ok':False,'error':'invalid_card'}
            text = json.dumps(card,ensure_ascii=False,indent=2)
    except httpx.RequestError:
        return {'ok':False,'error':'connection_failed'}
    except (ValueError,RecursionError):
        return {'ok':False,'error':'invalid_document'}
    if find is not None:
        hit = re.compile(re.escape(find.strip()), re.IGNORECASE).search(text, offset) if offset <= len(text) else None
        if not hit:
            return {'ok':True,'entity':entity,'found':False,'length':len(text),'text':'','next_offset':None}
        start, end = max(0,hit.start()-520), min(len(text),hit.end()+1000)
        while len(json.dumps(text[start:end],ensure_ascii=True)) > 4500:
            start = hit.start() - (hit.start()-start)*3//4
            end = hit.end() + (end-hit.end())*3//4
        return {'ok':True,'entity':entity,'found':True,'match_offset':hit.start(),'offset':start,'length':len(text),'text':text[start:end],'next_offset':hit.end() if hit.end() < len(text) else None}
    end = min(len(text), offset + 4100)
    while end > offset and len(json.dumps(text[offset:end],ensure_ascii=True)) > 5100:
        end = offset + max(1,(end-offset)*3//4)
    return {'ok':True,'entity':entity,'offset':offset,'length':len(text),'text':text[offset:end],'next_offset':end if end < len(text) else None}


def run(args, kit):
    with httpx.Client(timeout=8,trust_env=False,follow_redirects=False) as client:
        return lookup(args,client)
