from logic import candidates,scope

def test(run,kit):
    rows=[
        {'sku':'stock-fee','kind':'goods'}, {'sku':'spent','kind':'goods','status':'sold'},
        {'sku':'six','kind':'food','expires_at':21610},
        {'sku':'over','kind':'food','expires_at':21611},
        {'sku':'expired','kind':'food','expires_at':10},
    ]
    a=candidates(rows,10)
    assert a=={'six','stock-fee'}
    f=scope({'rank_delta':-1,'inventory':rows,'other':42},a)
    assert f['rank_delta']==0 and f['other']==42 and len(f['inventory'])==2
