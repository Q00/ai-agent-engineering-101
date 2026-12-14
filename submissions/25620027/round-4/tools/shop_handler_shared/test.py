from logic import buying_text,preview
def test(run,kit):
    assert run({},kit)['mode']=='shared existing storefront reply helpers'
    assert buying_text('G11111111 결제서 주세요','G11111111')
