def test(run,kit):
 r=run({'text':'사과 구매 결제서 보내주세요'},kit)
 assert '결제서' in r['reply'] and 'data' not in r
