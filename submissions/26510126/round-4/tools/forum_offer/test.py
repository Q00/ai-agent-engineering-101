from types import SimpleNamespace

def test(run, kit):
    correction = '정정합니다.'
    assert run({'correction': correction}, kit)['text'] == correction
    assert 'error' in run({'correction': True}, kit)
    shop = SimpleNamespace(name='thisjonghoon', shop_url='https://a2a-r4.jghn.dev/')
    unit = {'sku':'G159be1f8','name':'취나물','grade':'C','list_price':3950,'expires_at':1796257609}
    from logic import offer_text
    assert '2,400원' in offer_text(unit, shop)
    assert '7,490원' in offer_text(dict(unit, sku='Gab7c8b3d'), shop)