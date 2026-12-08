import ast,re
from logic import transform,A,B

def test(run,kit):
    src='def answer(q):\n'+A+B+'        return None\ndef _signed_switch():pass\n'
    out=transform(src);assert transform(out)==out
    assert out.index('fixed_amount!=p')<out.index('if not (_explicit_buy')
    ns={'re':re,'_explicit_buy':lambda q:'구매하겠습니다' in q and '사지 않겠습니다' not in q};exec(compile(out,'test','exec'),ns);terms=ns['_fixed_amount_terms']
    q='구매하겠습니다. 독도사랑 새청무 쌀 5kg A등급, 14,490크레딧 조건으로 지금 서명 결제서를 발급해 주세요.'
    a,t=terms(q,q);assert a==14490 and '조건으로' not in t
    q='14,490크레딧 조건으로 구매하겠습니다. 소비기한이 넉넉하면 결제서 주세요.';assert '넉넉하면' in terms(q,q)[1]
    for q in ['14,490크레딧 조건이면 구매하겠습니다','14,490크레딧 조건으로 가격만 알려주세요','14,490크레딧 조건으로 사지 않겠습니다','14,49크레딧 조건으로 구매하겠습니다','14,490크레딧 조건으로 또는 14,000원 조건으로 구매하겠습니다']:
        assert terms(q,q)==(None,q)
    return {'ok':True}
