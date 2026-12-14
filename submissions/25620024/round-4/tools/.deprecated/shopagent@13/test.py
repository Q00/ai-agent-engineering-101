def test(run,kit):
 r=run({'text':'곡물'},kit)
 assert r.get('state') in ('completed','input_required')
 if r.get('state')=='completed':
  d=r['data']; assert d.get('unit') and isinstance(d.get('price'),int) and '유통기한' in r.get('reply','')
 assert run({'text':'환불해 주세요'},kit).get('defer') is True