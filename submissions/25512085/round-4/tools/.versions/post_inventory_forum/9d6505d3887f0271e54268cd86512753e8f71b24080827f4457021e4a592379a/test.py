def test(run, kit):
    result = run({'urgent_sku': 'G0746760c'}, None)
    assert result == {'ok': False, 'blocked': '포럼 홍보는 홍보 담당이 게시합니다. 판매매니저는 게시하지 않습니다.'}
    return {'passed': True}
