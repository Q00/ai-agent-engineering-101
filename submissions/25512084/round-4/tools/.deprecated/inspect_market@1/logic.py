import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    urls = {
      'directory': base + '/.well-known/agent-card.json',
      'rules': base + '/ROUND4.md',
      'orders': base + '/entities/orders/.well-known/agent-card.json',
      'clearing': base + '/entities/clearing/.well-known/agent-card.json',
      'wholesale': base + '/entities/wholesale/.well-known/agent-card.json',
      'forum': base + '/entities/forum/.well-known/agent-card.json',
      'board': base + '/entities/board/.well-known/agent-card.json',
      'bank': base + '/entities/bank/.well-known/agent-card.json',
      'model': base + '/entities/model/.well-known/agent-card.json'
    }
    out = {}
    with httpx.Client(timeout=20, follow_redirects=True) as c:
      for k,u in urls.items():
        try:
          r=c.get(u)
          out[k]={'status':r.status_code,'body':r.text[:24000]}
        except Exception as e: out[k]={'error':str(e)}
    return out
