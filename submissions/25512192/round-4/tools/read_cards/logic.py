import httpx

def run(args, kit):
    out={}
    for url in args.get('urls',[]):
        try:
            r=httpx.get(url,timeout=15)
            out[url]={'status':r.status_code,'body':r.json()}
        except Exception as e:
            out[url]={'error':str(e)}
    return out
