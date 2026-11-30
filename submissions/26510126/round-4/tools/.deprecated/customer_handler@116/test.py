def test(run,kit):
 r=run({'text':'사과 결제서 부탁합니다'},kit)
 assert not (r.get('data') or {}).get('checkout_jwt')
 assert '중지' in r['reply']