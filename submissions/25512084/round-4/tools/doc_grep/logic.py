import httpx


def _text(resp):
    try:
        j = resp.json()
        return str(j)
    except Exception:
        return resp.text or ''


def run(args, kit):
    keywords = [k for k in (args.get('keywords') or []) if k]
    urls = args.get('urls') or ['https://market.ourolabs.ai/ROUND4.md']
    width = int(args.get('width') or 200)
    sources, errors = [], []
    for u in urls:
        try:
            r = httpx.get(u, timeout=30, follow_redirects=True)
            body = _text(r)
        except Exception as e:
            errors.append({'url': u, 'error': str(e)})
            continue
        low = body.lower()
        ms = []
        for k in keywords:
            idx = 0
            kl = k.lower()
            while True:
                i = low.find(kl, idx)
                if i < 0:
                    break
                s = max(0, i - width)
                ms.append({'keyword': k, 'context': body[s:i + len(k) + width]})
                idx = i + len(k)
                if len(ms) > 200:
                    break
        sources.append({'url': u, 'status': r.status_code, 'size': len(body), 'matches': ms[:60]})
    return {'sources': sources, 'errors': errors}
