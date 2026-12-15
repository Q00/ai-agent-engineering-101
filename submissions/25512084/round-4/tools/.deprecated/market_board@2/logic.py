import httpx

def run(args, kit):
    items = args.get('items') or ['leaderboard']
    out = {}
    with httpx.Client(base_url=kit.market, timeout=40) as c:
        for it in items:
            if it == 'leaderboard':
                out['leaderboard'] = c.get('/api/board').json()
            elif it == 'stats':
                out['stats'] = c.get('/api/stats').json()
            elif it == 'shops':
                r = c.get('/api/shops', headers={'authorization': 'Bearer ' + kit.token('shop')})
                out['shops'] = r.json()
            elif it == 'agents':
                out['agents'] = c.get('/api/agents').json()
            else:
                out[it] = 'unknown item'
    return out
