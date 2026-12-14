from logic import budget, COIN, window_clear, read_ledger

def test(run,kit):
    at=1795587000
    assert budget({},30*COIN,at) is None
    assert budget({},30*COIN+1,at)=='per_transfer_cap'
    log={'a':{'ts':at-20,'status':'paid','wei':145*COIN}}
    assert budget(log,5*COIN,at) is None
    assert budget(log,5*COIN+1,at)=='daily_cap'
    assert not window_clear(lambda _: {'open':True,'opens_at':at+700},lambda:at)
    assert window_clear(lambda _: {'open':False,'opens_at':at+700},lambda:at)
    a='0x'+'1'*64;b='0x'+'2'*64;d='3'*64
    sale={'seq':1,'round':4,'kind':'settle','data':{'tx_hash':a,'checkout_hash':d}}
    bad={'seq':2,'round':4,'kind':'settle','data':{'tx_hash':b,'checkout_hash':d}}
    rows,seen,_,_=read_ledger(lambda _:[sale,bad],b,a,d,'OURS','https://ours.test')
    assert len(rows)==2 and seen
