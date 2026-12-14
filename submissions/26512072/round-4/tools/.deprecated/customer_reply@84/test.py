def test(run,kit):
 r=run({'text':'쌀 있어요?'},kit)
 assert '결제하지' in r['reply'] and not r.get('data')
