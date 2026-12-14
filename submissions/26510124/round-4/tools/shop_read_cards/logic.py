import json,time,httpx
from pathlib import Path

def run(args,kit):
    base=kit.market
    out={'observed_at':int(time.time()),'errors':[],'cards':{}}
    def get(url):
        r=httpx.get(url,timeout=20)
        r.raise_for_status()
        return r.json()
    try:
        directory=get(base+'/.well-known/agent-card.json')
    except Exception as e:
        return {'ok':False,'error':'directory: '+str(e)}
    out['cards']['directory']=directory
    for ent in directory.get('entities',[]):
        try:
            out['cards'][ent['id']]=get(ent['card'])
        except Exception as e:
            out['errors'].append('%s: %s'%(ent.get('id'),e))
    doc_url=directory.get('documentationUrl') or directory.get('documentation')
    if doc_url:
        try:
            r=httpx.get(doc_url,timeout=20); r.raise_for_status(); out['doc']=r.text; out['documentationUrl']=doc_url
        except Exception as e:
            out['errors'].append('doc: '+str(e)); out['doc']=''
    else:
        out['doc']=''
        out['errors'].append('doc: missing documentationUrl')
    p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
    (p/'cards.json').write_text(json.dumps(out,ensure_ascii=False,indent=1))
    ent=args.get('entity')
    if ent:
        return {'ok':True,'card':out['cards'].get(ent),'errors':out['errors']}
    summary={}
    for k,c in out['cards'].items():
        if k=='directory' or not isinstance(c,dict): continue
        skills=[]
        for s in c.get('skills',[]):
            if not isinstance(s,dict): continue
            x={'id':s.get('id'),'description':s.get('description'),'http':s.get('http'),'supportedInterfaces':s.get('supportedInterfaces')}
            skills.append(x)
        summary[k]={'supportedInterfaces':c.get('supportedInterfaces'),'skills':skills}
    n=int(args.get('doc_chars') or 6000)
    return {'ok':True,'summary':summary,'doc':out['doc'][:n],'doc_len':len(out['doc']),'documentationUrl':out.get('documentationUrl'),'errors':out['errors']}
