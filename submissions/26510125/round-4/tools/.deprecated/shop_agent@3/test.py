def test(run,kit):
 r=run({'text':'토퍼 있나요?'},kit)
 assert '35,900' in r['reply']
 assert '29,900' in r['reply']
 assert r['state']=='input_required'
