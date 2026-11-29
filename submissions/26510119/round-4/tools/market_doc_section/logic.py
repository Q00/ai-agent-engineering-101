import httpx

def run(args, kit):
    r = httpx.get('https://market.ourolabs.ai/ROUND4.md', timeout=30, follow_redirects=True)
    t = r.text
    i = t.find('kit v5')
    if i < 0:
        i = t.find('Round 4 kit')
    if i < 0:
        i = max(0, len(t) - 8000)
    start = int(args.get('offset', 0)) if isinstance(args, dict) else 0
    seg = t[i + start: i + start + 8000]
    return {'status': r.status_code, 'total': len(t), 'section': seg}
