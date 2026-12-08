def test(run,kit):
    patch=run.__globals__['patch']
    s="def f(head,text,lines,_CHAIN):\n        head=_CHAIN.sub('등급, ',head)\n    return {'reply':'현재 확인한 판매 조건입니다.'}\n"
    p=patch(s); assert '가까운' in p and '총수량' in p and p.count('_CHAIN.sub')==1
    return {'ok':True}