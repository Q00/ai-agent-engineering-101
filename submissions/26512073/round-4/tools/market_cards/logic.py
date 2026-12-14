import httpx
from concurrent.futures import ThreadPoolExecutor
IDS=['directory','orders','clearing','wholesale','forum','board','bank','model']
def run(args, kit):
    ids=args.get('ids',IDS)
    if not isinstance(ids,list) or any(x not in IDS for x in ids):
        return {'error':'invalid ids'}
    def fetch(x):
        path=('' if x=='directory' else '/entities/'+x)+'/.well-known/agent-card.json'
        try:
            r=httpx.get('https://market.ourolabs.ai'+path,timeout=8)
            r.raise_for_status()
            return x,r.json()
        except Exception as e:
            return x,{'error':str(e)}
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(fetch,ids))