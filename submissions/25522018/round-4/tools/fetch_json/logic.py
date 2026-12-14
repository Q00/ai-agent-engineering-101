import httpx, json

def run(args, kit):
    url=args.get('url')
    if not url:
        return {'error':'no url'}
    r=httpx.get(url, timeout=30)
    r.raise_for_status()
    return {'json': json.dumps(r.json(), ensure_ascii=True)}