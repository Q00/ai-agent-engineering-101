def test(run,kit):
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'계란 20구랑 취나물 주세요'},kit);assert 'checkout_jwt' in r.get('data',{})
 h=[{'role':'user','content':'쌀 5kg이랑 계란 20구 주세요'},{'role':'assistant','content':'햅쌀 5kg 결제서입니다'}]
 r=run({'text':'다음','history':h},kit);assert 'checkout_jwt' in r.get('data',{}) and '계란' in r.get('reply','')