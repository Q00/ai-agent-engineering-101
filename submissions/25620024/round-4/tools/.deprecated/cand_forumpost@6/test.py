def test(run,kit):
 f=run.__globals__['change']
 t='[아마-ZONE] 다담 찌개 3종 택1 B 3,000\n상세'
 s=f(t,{})
 assert '다담 된장·청국장·우렁강된장 찌개양념 3종 중 택1' in s[:240] and '용량 미확인' in s
 assert f('계란 B 3,000',{})=='계란 B 3,000'
 assert '용량 미확인' not in f(t,{'items':[{'name':'다담 3종 택1','size':'130g'}]})
