def test(run,kit):
 assert '가격' in run({'text':'계란 얼마예요?'},kit)['reply']
 assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True
