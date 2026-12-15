import httpx, json
def run(args, kit):
    base = 'https://burns-advisor-threatening-supplemental.trycloudflare.com'
    path = args.get('path') or '/.well-known/acp.json'
    out = {}
    try:
        r = httpx.get(base + path, timeout=25)
        out['status'] = r.status_code
        txt = r.text
        try:
            out['json'] = r.json()
        except Exception:
            out['text'] = txt[:2000]
    except Exception as e:
        out['error'] = repr(e)
    return out
