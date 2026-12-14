import httpx, json

def run(args, kit):
    base = kit.market.rstrip('/')
    e = args.get('entity')
    url = args.get('url')
    if not url:
        if not e:
            return {'entities': ['directory', 'orders', 'clearing', 'wholesale', 'forum', 'board', 'bank', 'model', 'doc']}
        if e == 'directory':
            url = base + '/.well-known/agent-card.json'
        elif e == 'doc':
            url = base + '/ROUND4.md'
        else:
            url = base + '/entities/%s/.well-known/agent-card.json' % e
    with httpx.Client(timeout=20, follow_redirects=True) as c:
        r = c.get(url)
        try:
            j = r.json()
            s = json.dumps(j, ensure_ascii=False)
            return j if len(s) < 30000 else s[:30000]
        except Exception:
            return r.text[:30000]
