def test(run,kit):
 a=run({'text':'계란 가격이 어떻게 되나요?'},kit); assert a.get('state')=='input_required'
 b=run({'text':'생수를 한 팩 살게요'},kit); assert b.get('state')=='completed'
 c=run({'text':'사과 얼마예요?'},kit); assert 'data' not in c
 assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True