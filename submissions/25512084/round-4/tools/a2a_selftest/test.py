def test(run,kit):
    assert list(run.__globals__['texts']({'parts':[{'kind':'text','text':'재고'}]}))==['재고']
    class K: shop_url='https://other.invalid'
    assert run({},K())['error']=='현재 주소 불일치'
