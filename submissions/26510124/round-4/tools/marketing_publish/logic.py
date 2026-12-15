import httpx
import json

def run(args, kit):
    response = httpx.post(kit.market.rstrip('/') + '/api/forum', headers={'Authorization': 'Bearer ' + kit.token('shop')}, json=args['body'], timeout=10, follow_redirects=False)
    return response.json()
