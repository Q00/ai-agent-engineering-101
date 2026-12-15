import time
def test(run, kit):
    g = run.__globals__
    assert g['pe_size']('계란 20구') < g['pe_size']('계란 40구')
    names = ['손님%d' % i for i in range(40)]
    on = next(n for n in names if g['pe_arm'](n) == 'on')
    off = next(n for n in names if g['pe_arm'](n) == 'off')
    assert g['pe_arm'](off, {'persona_ab': {'on': False}}) == 'on'
    pe = {'ours': 2, 'last_buy_from_us': {'item': '둥굴레차', 'grade': 'A'}, 'pack': 'small'}
    bf = lambda a, k, ns: {'reply': '쌀 있습니다 16,000원', 'state': 'completed'}
    ns = {'st_params': lambda: {}, 'm_rank': lambda ops, *x, **k: ops}
    r = g['pe_apply']({'text': '쌀 있나요?', 'claimed_from': off, '_pe': pe}, kit, ns, bf)
    assert r['reply'] == '쌀 있습니다 16,000원', r
    assert g['PE_LAST']['arm'] == 'off' and g['PE_LAST']['head'] is False
    r = g['pe_apply']({'text': '쌀 있나요?', 'claimed_from': on, '_pe': pe}, kit, ns, bf)
    assert r['reply'].startswith('지난번 둥굴레차 A등급') and r['reply'].endswith('16,000원'), r
    L = g['PE_LAST']
    assert L['arm'] == 'on' and L['head'] is True and L['pack'] == 'small' and L['who'] == on
    ns2 = {'st_params': lambda: {'persona_ab': {'on': False}}, 'm_rank': ns['m_rank']}
    r = g['pe_apply']({'text': '쌀', 'claimed_from': off, '_pe': pe}, kit, ns2, bf)
    assert r['reply'].startswith('지난번') and g['PE_LAST']['arm'] == 'on'
    ns3 = {'st_params': lambda: 1 / 0, 'm_rank': ns['m_rank']}
    assert g['pe_apply']({'text': '쌀', 'claimed_from': off, '_pe': pe}, kit, ns3, bf)['reply']
    now = time.time()
    u = {'unit': 'u1', 'sku': 'G33333333', 'name': '햅쌀 5kg', 'category': '쌀', 'list_price': 20000, 'kind': 'food', 'cost': 10000, 'supplied_at': now - 3600, 'expires_at': now + 700 * 3600, 'grade': 'A', 'cert': {}}
    d = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), d)
    rr = d['run']({'text': '쌀 있나요?', 'claimed_from': on, '_units': [u]}, kit)
    assert isinstance(rr, dict) and rr.get('reply'), rr
