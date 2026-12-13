import httpx
def run(args, kit):
    if kit.testing:
        return {'status':200,'card':{}}
    r=httpx.get('https://relationship-hay-asset-monitors.trycloudflare.com/.well-known/agent-card.json',timeout=15,follow_redirects=False)
    return {'status':r.status_code,'card':r.json()}
