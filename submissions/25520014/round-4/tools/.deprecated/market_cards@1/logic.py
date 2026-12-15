import httpx

def run(args, kit):
    paths=['/.well-known/agent-card.json','/entities/orders/.well-known/agent-card.json','/entities/clearing/.well-known/agent-card.json','/entities/wholesale/.well-known/agent-card.json','/entities/forum/.well-known/agent-card.json','/entities/board/.well-known/agent-card.json','/entities/bank/.well-known/agent-card.json','/ROUND4.md']
    with httpx.Client(timeout=20) as c:
        return {p:{'status':(r:=c.get(kit.market+p)).status_code,'body':r.text} for p in paths}
