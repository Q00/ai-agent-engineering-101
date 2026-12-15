import httpx
import json

def run(args, kit):
    base = kit.market.rstrip('/')
    inventory = httpx.get(base + '/api/inventory', headers={'Authorization': 'Bearer ' + kit.token('shop')}, timeout=10, follow_redirects=False)
    inventory.raise_for_status()
    restock = httpx.get(base + '/api/restock', timeout=10, follow_redirects=False)
    restock.raise_for_status()
    forum = httpx.get(base + '/api/forum?role=buyer&limit=100', timeout=10, follow_redirects=False)
    forum.raise_for_status()
    return {'inventory': inventory.json(), 'restock': restock.json(), 'forum': forum.json()}
