from types import SimpleNamespace
def test(run,kit):
    assert run({'correction':'정정합니다.'},kit)['text']=='정정합니다.'
    assert run({'text':'재고 안내입니다.'},kit)['text']=='재고 안내입니다.'
    assert 'error' in run({'text':True},kit)
    from logic import offer_text
    s=SimpleNamespace(name='thisjonghoon',shop_url='https://a2a-r4.jghn.dev/');u={'sku':'Gca5eec8','name':'하이탑','grade':'C','list_price':46860,'expires_at':None}
    assert '46,860원' in offer_text(u,s)