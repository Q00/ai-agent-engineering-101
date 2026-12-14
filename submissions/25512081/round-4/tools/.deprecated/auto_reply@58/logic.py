# auto_reply v54 logic: _sign 축소 적용 (기존 로직 유지)
import uuid, re, json, math

def _sign(kit, u, price):
    t = 't' + uuid.uuid4().hex[:6]
    p = {'item': u['sku'], 'price': int(price), 'unit': u['unit'], 'task': t}
    return kit.sign_jwt(p, 'shop'), p

def run(args, kit):
    return {'reply': '', 'state': 'input_required'}
