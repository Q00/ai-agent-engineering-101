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
            s = json.dumps(r.json(), ensure_ascii=False)
        except Exception:
            s = r.text
    o = int(args.get('offset', 0))
    n = int(args.get('length', 6000))
    return {'total': len(s), 'offset': o, 'text': s[o:o + n]}
