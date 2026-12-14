def test(run,kit):
 assert run({'text':'계란 가격이 어떻게 되나요?'},kit).get('state')=='input_required'
 assert run({'text':'생수를 한 팩 살게요'},kit).get('state')=='completed'
 assert run({'text':'사과 얼마예요?'},kit).get('state')=='input_required'
 assert run({'text':'계란 소비기한이 언제까지인가요?'},kit).get('defer') is True
 assert run({'text':'생수 살 만하네요'},kit).get('state')=='completed'
 assert run({'text':'생수 결제 안내 보내주세요'},kit).get('state')=='completed'
 assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True