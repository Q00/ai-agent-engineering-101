def test(run,kit):
 r=run({'text':'재고 구매 결제서'},kit)
 assert not (r.get('data') or {}).get('checkout_jwt')
