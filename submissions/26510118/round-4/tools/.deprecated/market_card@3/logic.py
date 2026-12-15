import json
import re
from urllib.parse import quote
import httpx

BASE = 'https://market.ourolabs.ai'
REPO = 'https://api.github.com/repos/Q00/agent-market'
CARDS = 'directory orders clearing wholesale forum board bank model'.split()
SOURCE = re.compile(r'market/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.py')

def lookup(args, c):
    e, off, word = args.get('entity','directory'), args.get('offset',0), args.get('find')
    if not isinstance(e,str) or e not in CARDS+['docs','source_tree','source'] or type(off) is not int or off < 0 or (word is not None and (not isinstance(word,str) or not 1 <= len(word.strip()) <= 100)):
        return {'ok':False,'error':'invalid_arguments'}
    accept = 'application/json'
    if e in CARDS:
        url = BASE + ('' if e == 'directory' else '/entities/' + e) + '/.well-known/agent-card.json'
    elif e == 'docs':
        url, accept = BASE + '/ROUND4.md', 'text/plain, text/markdown'
    elif e == 'source_tree':
        url, accept = REPO + '/git/trees/HEAD?recursive=1', 'application/vnd.github+json'
    else:
        path = args.get('path')
        if not isinstance(path,str) or len(path)>200 or not SOURCE.fullmatch(path):
            return {'ok':False,'error':'invalid_source_path'}
        url, accept = REPO + '/contents/' + quote(path), 'application/vnd.github.raw+json'
    try:
        with c.stream('GET',url,headers={'Accept':accept,'Accept-Encoding':'identity','User-Agent':'kiro-market-doc-reader'}) as r:
            if r.status_code!=200:
                return {'ok':False,'error':'http_error','status':r.status_code}
            if r.headers.get('content-encoding','identity').lower()!='identity':
                return {'ok':False,'error':'unexpected_encoding'}
            data=bytearray()
            for chunk in r.iter_bytes():
                if len(data)+len(chunk)>1048576:
                    return {'ok':False,'error':'document_too_large'}
                data.extend(chunk)
        if e in CARDS:
            card=json.loads(data)
            if not isinstance(card,dict):
                raise ValueError()
            text=json.dumps(card,ensure_ascii=False,indent=2)
        elif e=='source_tree':
            tree=json.loads(data)
            paths=sorted(p for row in tree['tree'] if row.get('type')=='blob' and isinstance(p:=row.get('path'),str) and SOURCE.fullmatch(p))
            text='\n'.join(paths)
            if tree.get('truncated'):
                text+='\n[GitHub tree truncated]'
        else:
            text=data.decode('utf-8-sig')
    except httpx.RequestError:
        return {'ok':False,'error':'connection_failed'}
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return {'ok':False,'error':'invalid_document'}
    result={'ok':True,'entity':e,'length':len(text)}
    if word is not None:
        hit=re.compile(re.escape(word.strip()),re.I).search(text,off) if off<=len(text) else None
        if hit is None:
            return dict(result,found=False,text='',next_offset=None)
        a,b=max(0,hit.start()-520),min(len(text),hit.end()+1000)
        while len(json.dumps(text[a:b],ensure_ascii=True))>4500:
            a=hit.start()-(hit.start()-a)*3//4
            b=hit.end()+(b-hit.end())*3//4
        return dict(result,found=True,match_offset=hit.start(),offset=a,text=text[a:b],next_offset=hit.end() if hit.end()<len(text) else None)
    end=min(len(text),off+4100)
    while end>off and len(json.dumps(text[off:end],ensure_ascii=True))>5100:
        end=off+max(1,(end-off)*3//4)
    return dict(result,offset=off,text=text[off:end],next_offset=end if end<len(text) else None)

def run(args,kit):
    with httpx.Client(timeout=8,trust_env=False,follow_redirects=False) as c:
        return lookup(args,c)
