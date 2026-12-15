import httpx
from urllib.parse import urlsplit

def run(args, kit):
    paths = args.get('paths', [])
    if not isinstance(paths, list) or len(paths) > 20:
        return {'error':'invalid paths'}
    out = []
    with httpx.Client(timeout=15, follow_redirects=False) as client:
        for path in paths:
            if not isinstance(path,str) or not path.startswith('/') or path.startswith('//') or urlsplit(path).netloc or '\\' in path:
                out.append({'path':str(path),'error':'invalid path'})
                continue
            try:
                r=client.get(kit.market.rstrip('/')+path)
                out.append({'path':path,'status':r.status_code,'content_type':r.headers.get('content-type',''),'body':r.text[:100000]})
            except Exception as e:
                out.append({'path':path,'error':str(e)})
    return {'results':out}
