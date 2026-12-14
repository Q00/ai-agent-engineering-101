def test(run,kit):
 r=run({'text':'우유'},kit)
 assert r.get('state') in ('completed','input_required')
 r=run({'text':'환불하고 싶어요'},kit)
 assert r.get('defer') is True