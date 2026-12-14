from logic import compartment, phase, acknowledged

def test(run,kit):
    now=100
    a={'unit':'a','sku':'Gabcdef11','kind':'food','grade':'C','name':'계란 20구','expires_at':20000}
    request,stock,status=compartment({'grade':'B'},[a],'B등급 이상',{},'mine',now)
    assert status=='ready' and stock==[a] and request['text']=='B등급 이상'
    hold={'a':{'until':200,'task':'another'}}
    b={**a,'grade':'B'}
    assert phase(b,'B등급',hold,'mine',199)=='reserved'
    assert phase(b,'B등급',hold,'mine',200)=='ready'
    assert phase({**b,'expires_at':1900},'',{},'mine',now)=='conditions'
    assert acknowledged('빵은 알겠습니다. 생선으로 할게요.','빵')
