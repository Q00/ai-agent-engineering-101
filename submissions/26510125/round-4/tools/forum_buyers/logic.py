import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/forum',params={'role':'buyer','limit':100},timeout=10);r.raise_for_status();return r.json()
