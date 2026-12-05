import json, math, time, uuid, base64

def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()

def _floor_price(cost):
    return math.ceil((cost * 1.1 + 210) / 0.99)

def run(args, kit):
    text = (args.get('text') or '').strip()
    history = args.get('history') or []
    data = args.get('data') or {}
    return {'reply': '처리 중', 'state': 'input_required'}
