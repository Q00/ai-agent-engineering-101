def test(run, kit):
    n = 1795525000
    U = [{'unit': 'u1', 'sku': 'Gd0000004', 'name': '햅쌀 5kg', 'category': '쌀·잡곡', 'list_price': 20000, 'cost': 7000, 'grade': 'C', 'kind': 'food', 'expires_at': n + 6 * 86400, 'cert': {}},
         {'unit': 'u2', 'sku': 'Gd0000004', 'name': '햅쌀 5kg', 'category': '쌀·잡곡', 'list_price': 20000, 'cost': 9000, 'grade': 'A', 'kind': 'food', 'expires_at': n + 25 * 86400, 'cert': {}},
         {'unit': 'u3', 'sku': 'Ga0000001', 'name': '서울우유 1L', 'category': '우유·두유', 'list_price': 4000, 'cost': 1500, 'grade': 'A', 'kind': 'food', 'expires_at': n + 80 * 3600, 'cert': {}},
         {'unit': 'u4', 'sku': 'Gb0000002', 'name': '유정란 10구', 'category': '계란', 'list_price': 6000, 'cost': 2500, 'grade': 'B', 'kind': 'food', 'expires_at': n + 70 * 3600, 'cert': {}},
         {'unit': 'u5', 'sku': 'Gc0000003', 'name': '부사 사과 1.5kg', 'category': '신선과일', 'list_price': 12000, 'cost': 5000, 'grade': 'A', 'kind': 'food', 'expires_at': n + 40 * 3600, 'cert': {}},
         {'unit': 'u6', 'sku': 'Ge0000005', 'name': '신고 배 2입', 'category': '신선과일', 'list_price': 10000, 'cost': 4000, 'grade': 'B', 'kind': 'food', 'expires_at': n + 30 * 3600, 'cert': {}}]
    sh = {'Gd0000004': 720, 'Ga0000001': 96, 'Gb0000002': 96, 'Gc0000003': 48, 'Ge0000005': 48}
    c = lambda t, s=None: run({'text': t, 'claimed_from': 'kim', '_units': U, '_shelf': sh, '_sess': s if s is not None else {}}, kit)
    r = c('쌀 있나요? 서명된 결제 영수증도 부탁드려요')
    assert r['state'] == 'completed' and r['data']['grade'] == 'A' and '2번' in r['reply'], r
    r = c('우유나 두유, 계란 중 있는 것')
    assert '우유' in r['reply'] and '유정란' in r['reply'], r
    assert c('고등어 있어요? 예산 만 원쯤')['state'] == 'input_required'
    s = {}
    r = c('과일 뭐 있어요?', s)
    assert '2번' in r['reply'], r
    r = c('2번이요', s)
    assert r['data']['sku'] == 'Ge0000005', r
    assert c('세탁기 있나요?')['state'] == 'input_required'
    assert c('사과가 상했어요 환불해 주세요').get('defer')
