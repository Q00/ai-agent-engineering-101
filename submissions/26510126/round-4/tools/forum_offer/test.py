from types import SimpleNamespace

def test(run, kit):
    assert run({'correction':'정정합니다.'},kit)['text']=='정정합니다.'
    assert 'error' in run({'correction':True},kit)
    from logic import offer_text
    shop=SimpleNamespace(name='thisjonghoon',shop_url='https://a2a-r4.jghn.dev/')
    u={'sku':'Gca5eec8c','name':'하이탑','grade':'C','list_price':46860,'expires_at':None}
    assert '46,860원' in offer_text(u,shop)
    assert '실물 상태는 별도 확인하지 않았습니다' in offer_text(u,shop)