import httpx

def run(args, kit):
    out=[]
    for path in args.get('paths',[]):
        if not isinstance(path,str) or not path.startswith('/'):
            continue
        r=httpx.get(kit.market+path,timeout=10)
        item={'path':path,'status':r.status_code}
        try:
            x=r.json()
            if isinstance(x,dict):
                item['name']=x.get('name'); item['version']=x.get('version')
                item['skills']=[{'id':s.get('id'),'name':s.get('name'),'http':s.get('http'),'description':s.get('description')} for s in x.get('skills',[]) if isinstance(s,dict)]
                if path=='/api/chain': item['chain']=x
            else: item['body_type']=type(x).__name__
        except Exception:
            item['text']=r.text[:2000]
        out.append(item)
    return {'results':out}