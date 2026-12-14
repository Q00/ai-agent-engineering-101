from logic import paid_rows,thread_for,message
def test(run,kit):
    r={'buyer':'fixture','wei':4141000000000000000,'paid_at':1795805135,
       'receipt_verified':True,'auto_policy':'watch_duplicate_v1','status':'paid','tx_hash':'0x'+'c'*64}
    p={'author':'fixture','round':4,'role':'buyer','id':5,'ts':1795804626,'text':'SUNGJINHO에서 4,141크레딧 결제 후 물건을 못 받았습니다.'}
    assert thread_for(r,[p],'SUNGJINHO')==5
    assert thread_for(r,[{**p,'author':'wrong'}],'SUNGJINHO') is None
    assert list(paid_rows({'x':r}))==[('x',r)]
    assert not list(paid_rows({'x':{**r,'receipt_verified':False}}))
    assert '4,141원 환불 완료' in message(r) and message(r).endswith(r['tx_hash'])
