import json, httpx

def run(args, kit):
    args = args or {}
    urls = args.get('urls') or []
    to = int(args.get('timeout') or 15)
    out = []
    for u in urls:
        rec = {'url': u}
        try:
            r = httpx.get(u, timeout=to, follow_redirects=True)
            rec['status'] = r.status_code
            ct = r.headers.get('content-type', '')
            rec['ctype'] = ct
            body = r.text or ''
            rec['len'] = len(body)
            try:
                rec['json'] = r.json()
            except Exception:
                rec['text'] = body[:600]
        except Exception as e:
            rec['error'] = '%s: %s' % (type(e).__name__, e)
        out.append(rec)
    return {'count': len(out), 'results': out}
