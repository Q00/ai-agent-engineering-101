def test(run,kit):
    assert run({'path':'https://invalid.example'},kit)['error']=='invalid_path'
    r=run({'path':'/a2a','text':'생수 재고 확인'},kit)
    assert r['card_status']==200 and r['card_name']=='fixture'
    assert r['rpc_status']==200 and r['reply']=='정보 확인' and not r['has_checkout_jwt']
    return True
