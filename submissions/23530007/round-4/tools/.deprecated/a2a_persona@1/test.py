import time
def test(run, kit):
    g = run.__globals__
    assert g['pe_size']('계란 20구') < g['pe_size']('계란 40구') and g['pe_size']('두부') is None
    mk = lambda n: {'u': {'name': n, 'category': '계란', 'grade': 'A'}, 'q': {'grade': 'A'}}
    ops = [mk('계란 40구'), mk('계란 20구')]
    assert g['pe_rank'](ops, 'small')[0]['u']['name'] == '계란 20구'
    assert g['pe_rank'](ops, 'large')[0]['u']['name'] == '계란 40구'
    assert g['pe_rank'](ops, 'normal')[0]['u']['name'] == '계란 40구'
    h = g['pe_head']({'ours': 2, 'last_buy_from_us': {'item': '둥굴레차', 'grade': 'A'}, 'unmet_now_in_stock': ['우유']})
    assert h.startswith('찾으시던 우유') and '지난번 둥굴레차 A등급' in h, h
    assert g['pe_head']({'ours': 1, 'last_buy_from_us': {'item': 'x'}}) == ''
    assert g['pe_vague']('뭐 있어요?') and not g['pe_vague']('계란 주세요')
    now = time.time()
    u = {'unit': 'u3', 'sku': 'G33333333', 'name': '햅쌀 5kg', 'category': '쌀', 'list_price': 20000, 'kind': 'food', 'cost': 10000, 'supplied_at': now - 3600, 'expires_at': now + 700 * 3600, 'grade': 'A', 'cert': {}}
    assert g['pe_sug']({'suggest': ['G33333333']}, [u], lambda x: {'price': 16000}).startswith('많이 찾으시는 것: 햅쌀 5kg')
    pe = {'pack': 'small', 'ours': 3, 'last_buy_from_us': {'item': '두부'}, 'who': {'age': 53, 'household': '자녀가족', 'job': '무직'}}
    r = g['pe_apply']({'text': '쌀 주세요', 'claimed_from': 'x', '_pe': pe}, kit, {}, lambda a, k, n: {'reply': 'OK', 'state': 'completed'})
    assert r['reply'].startswith('지난번 두부') and '53' not in r['reply'] and '자녀' not in r['reply'] and '무직' not in r['reply']
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    r = ns['run']({'text': '쌀 있나요?', 'claimed_from': '시험손님', '_units': [u], '_shelf': {}}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
