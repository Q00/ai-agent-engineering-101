from logic import reserve,MODE

def test(run,kit):
    x={'origin_tx':'0x'+'1'*64,'wei':8*10**18}
    a=reserve(x,x['origin_tx'],11,20,lambda:1795587000)
    b=reserve(x,x['origin_tx'],12,21,lambda:1795587001)
    assert a['status']=='pending' and a['auto_policy']==MODE
    assert a['wei']==x['wei'] and a['data']==b['data']
