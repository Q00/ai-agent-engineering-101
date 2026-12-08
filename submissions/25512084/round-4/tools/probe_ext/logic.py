import httpx

def run(args, kit):
    urls = (args or {}).get('urls') or []
    out = []
    for u in urls:
        rec = {'url': u}
        try:
            r = httpx.get(u, timeout=20, follow_redirects=True)
            rec['status'] = r.status_code
            body = r.text or ''
            try:
                rec['json'] = r.json()
            except Exception:
                rec['text'] = body[:700]
        except Exception as e:
            rec['error'] = '%s: %s' % (type(e).__name__, e)
        out.append(rec)
    return {'count': len(out), 'results': out}
