def test(run, kit):
    g = run.__globals__
    line = g['line_text']('한계란 유정란 20구', 'B', 60, 8429)
    for must in ('한계란 유정란 20구', '시장 인증 B등급', '남은 기한 60시간', '8,429크레딧', '결제서'):   # what a customer needs to buy
        assert must in line, must
    ln = {'sku': 'k', 'name': '총각김치', 'grade': 'C', 'units': [{}, {}]}
    c = {'lines': [ln], 'pct': 0, 'rpct': 3, 'epct': 0, 'ename': ''}
    took = {'promo': False, 'haggle': False, 'regular': True, 'event': False}
    a = g['quote_line'](c, 0, ln, {'hours': 20, 'clear': False}, 9000, took)
    assert 'A·B등급은 지금 없어' in a and '단골 3% 할인 적용' in a and '지금 재고 2개' in a and '결제서 드립니다' in a
    assert '5분간 잡아 두었습니다' in g['quote_line'](c, 1, ln, {'hours': 20}, 9000, took)    # the second pick is held, not signed
    assert '같이 사셔서 15% 할인 적용' in g['quote_line'](c, 0, ln, {'hours': 100}, 9000, {**took, 'bundle': True})
