def test(run,kit):
 r=run({'text':'사과 구매 결제서 부탁'},kit)
 assert '결제서 발급을 일시 중지' in r['reply'] and not r.get('data')
