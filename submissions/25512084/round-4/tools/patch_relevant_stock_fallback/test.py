import re, types
from logic import patch, OLD

def test(run,kit):
    src='def answer(q,core,inv,cn,now,refuse):\n    if True:\n'+OLD+"        if refuse:return '결제서는 발급하지 않았습니다. '+msg\n        return msg\n"
    out=patch(src); assert patch(out)==out
    env={'re':re}; exec(out,env)
    calls=[]
    def brief(*a): calls.append(True); return ['백미','계란']
    f=env['answer']; core=types.SimpleNamespace(stock_brief=brief)
    a=f('국내산 소포장 채소 재고 있나요? 결제서는 필요 없어요',core,[],{},0,True)
    assert '확인되지 않습니다' in a and '발급하지 않았습니다' in a and not calls
    assert '계란' in f('전체 재고 목록 보여주세요',core,[],{},0,False) and len(calls)==1
    try: patch('def answer():pass')
    except ValueError: pass
    else: raise AssertionError('must fail closed')