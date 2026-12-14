import httpx
import json

def run(args, kit):
    base = kit.market.rstrip('/')
    inventory = httpx.get(base + '/api/inventory', headers={'Authorization': 'Bearer ' + kit.token('shop')}, timeout=10, follow_redirects=False)
    inventory.raise_for_status()
    restock = httpx.get(base + '/api/restock', timeout=10, follow_redirects=False)
    restock.raise_for_status()
    buyer = httpx.get(base + '/api/forum?role=buyer&limit=100', timeout=10, follow_redirects=False)
    buyer.raise_for_status()
    shop_url = base + '/api/forum?role=shop&limit=100'
    since = args.get('shop_since')
    if type(since) is int and since > 0:
        shop_url += '&since=' + str(since)
    shop = httpx.get(shop_url, timeout=10, follow_redirects=False)
    shop.raise_for_status()
    return {'inventory': inventory.json(), 'restock': restock.json(), 'forum': buyer.json(), 'shop_forum': shop.json()}
