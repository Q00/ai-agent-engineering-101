SENT = ['계란하고 우유 있나요?', '감자 및 양파 주세요', '계란 2개 주세요', '쌀 1개랑 계란 3개요', 'rice and eggs please', '계란\n우유\n김치', '쌀이랑 계란, 김치 필요해요', '1번이랑 3번 주세요', '전부 살게요', '우유 빼고 주세요', '김치찌개 끓이려고요, 김치랑 두부 있나요?']

def U(i, sku, name, cat, lp, cost, exp):
    return {'unit': 'x%d' % i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': cost, 'supplied_at': 1795580000, 'expires_at': exp, 'grade': 'A', 'cert': {}}

def units():
    L = []
    spec = [('Gegg', '무항생제 계란 10구', '식품>우유·계란>계란', 6000, 3000, 1795900000, 4), ('Gmilk', '서울우유 1L', '식품>우유·계란>우유', 3500, 1800, 1795900000, 2), ('Grice', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000, 12000, 1797000000, 2), ('Gkim', '포기김치 2kg', '식품>김치·반찬>김치', 15000, 8000, 1796000000, 2), ('Gtofu', '국산콩 두부 300g', '식품>두부', 3000, 1200, 1795650000, 2), ('Gpot', '햇감자 1kg', '식품>신선야채>감자', 4000, 1600, 1795700000, 2), ('Gonion', '양파 1.5kg', '식품>신선야채>양파', 4000, 1600, 1795700000, 2)]
    i = 0
    for s in spec:
        for _ in range(s[6]):
            i += 1
            L.append(U(i, *s[:6]))
    return L

class K:
    def __init__(s, k):
        s.k = k; s.testing = True; s.market = k.market; s.name = k.name; s.shop_url = k.shop_url
    def sign_jwt(s, p, r):
        return s.k.sign_jwt(p, r)
    def token(s, r):
        return s.k.token(r)
    def __getattr__(s, n):
        return getattr(s.k, n)

def run(args, kit):
    nm = (args or {}).get('name') or 'a2a_new'
    ns = {}
    exec(open('tools/%s/logic.py' % nm, encoding='utf-8').read(), ns)
    sess = {}
    shelf = {'Gegg': 96, 'Gmilk': 96, 'Grice': 720, 'Gkim': 168, 'Gtofu': 24, 'Gpot': 48, 'Gonion': 48}
    out = []
    kk = K(kit)
    for t in SENT:
        try:
            r = ns['run']({'text': t, 'claimed_from': 'mc_test', '_units': units(), '_shelf': shelf, '_sess': sess, '_past': []}, kk)
            d = r.get('data') or {}
            co = d.get('checkouts') or ([{'sku': d.get('sku')}] if d.get('checkout_jwt') else [])
            out.append({'t': t[:20], 'n': len(co), 'skus': [c.get('sku') for c in co], 'st': r.get('state'), 'r': (r.get('reply') or '')[:110]})
        except Exception as e:
            out.append({'t': t[:20], 'err': str(e)[:120]})
    return {'name': nm, 'res': out}
