def test(run,kit):
 r=run({'text':'G0176d541 1개 8,900 크레딧으로 구매하고 싶습니다.'},kit)
 assert r['state']=='input_required' and 'checkout_jwt' not in r
 assert run({'text':'가격 알려주세요'},kit).get('defer') is True
 r=run({'text':'G0176d541 1개 8,900 크레딧 구매 확정','confirm':True},kit)
 assert r.get('error')=='test mode: issuance disabled'
