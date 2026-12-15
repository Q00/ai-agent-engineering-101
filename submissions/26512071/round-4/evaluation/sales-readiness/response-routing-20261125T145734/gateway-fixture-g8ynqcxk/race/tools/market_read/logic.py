import httpx
from urllib.parse import urlsplit

def safe(s):
    return s.encode('cp949','backslashreplace').decode('cp949')

def run(args, kit):
    paths=args.get('paths',[])
    if not isinstance(paths,list) or len(paths)>20:
        return {'error':'invalid paths'}
    out=[]
    with httpx.Client(timeout=15,follow_redirects=False) as client:
        for path in paths:
            if not isinstance(path,str) or not path.startswith('/') or path.startswith('//') or urlsplit(path).netloc or '\\' in path:
                out.append({'path':safe(str(path)),'error':'invalid path'})
                continue
            try:
                r=client.get(kit.market.rstrip('/')+path)
                out.append({'path':safe(path),'status':r.status_code,'content_type':safe(r.headers.get('content-type','')),'body':safe(r.text[:100000])})
            except Exception as e:
                out.append({'path':safe(path),'error':safe(str(e))})
    return {'results':out}
