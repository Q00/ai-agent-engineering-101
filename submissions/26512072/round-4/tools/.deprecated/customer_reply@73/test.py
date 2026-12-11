def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'쌀 5kg과 커피 있어요?'},kit)
 assert not r.get('defer')
 if r.get('data'): assert isinstance(r['data']['checkout_jwt'],str)
