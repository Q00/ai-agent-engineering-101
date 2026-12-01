def test(run,kit):
 r=run({'text':'가자미 결제서 보내주세요'},kit)
 assert not (r.get('data') or {}).get('checkout')
 assert '중지' in r['reply']
