import httpx
from urllib.parse import urlsplit

def normurl(s):
    if not isinstance(s,str) or not s: return ''
    p=urlsplit(s)
    if p.scheme not in ('http','https') or not p.netloc: return ''
    return (p.scheme+'://'+p.netloc.lower()+p.path.rstrip('/')).removesuffix('/.well-known/agent-card.json')

def summarize(board, name, url):
    if not isinstance(board,dict) or not isinstance(board.get('shops'),list): return {'found':False,'reason':'unexpected_board_shape'}
    shops=board['shops']; target=normurl(url); login=str(name).casefold()
    exact_url=[]; exact_name=[]
    for r in shops:
        if not isinstance(r,dict): continue
        card=r.get('card') or {}; owner=r.get('owner') or {}
        if not isinstance(card,dict): card={}
        if not isinstance(owner,dict): owner={}
        if target and target in (normurl(card.get('url')),normurl(r.get('url'))): exact_url.append(r)
        if login and login in (str(r.get('name','')).casefold(),str(owner.get('login','')).casefold()): exact_name.append(r)
    rows=exact_url or exact_name
    base={'round':board.get('round'),'shops_listed':len(shops),'ranks_only':board.get('ranks_only')}
    if len(rows)!=1: return dict(base,found=False,reason='ambiguous' if rows else 'not_found',matches=len(rows))
    row=rows[0]
    return dict(base,found=True,name=row.get('name'),rank=row.get('rank'),alive=row.get('alive'),matched_by='card_url' if exact_url else 'exact_account_name')

def run(args, kit):
    items=args.get('items') or ['leaderboard']; out={}; board=None
    with httpx.Client(base_url=kit.market,timeout=40) as c:
        for it in items:
            if it in ('leaderboard','my_rank'):
                if board is None:
                    r=c.get('/api/board'); r.raise_for_status(); board=r.json()
                out[it]=board if it=='leaderboard' else summarize(board,kit.name,kit.shop_url)
            elif it=='stats': out[it]=c.get('/api/stats').json()
            elif it=='shops': out[it]=c.get('/api/shops',headers={'authorization':'Bearer '+kit.token('shop')}).json()
            elif it=='agents': out[it]=c.get('/api/agents').json()
            else: out[it]='unknown item'
    return out
