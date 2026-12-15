import re
from logic import A,B,H,transform

def test(run,kit):
    src='def _fixed_amount_terms():pass\ndef answer():\n'+A+B+'        return None\n'+H+'):pass\n'
    out=transform(src);assert transform(out)==out
    ns={'re':re};exec(compile(out,'test','exec'),ns);p=ns['_quote_echo'];ok=ns['_quote_echo_ok']
    a='그 조건이면 구매하겠습니다. 독도사랑 새청무 쌀 5kg, 14,490크레딧, A등급, 잔여 580시간인 해당 상품에 한정해서 서명 결제서를 발급해 주세요.'
    b='네, 구매 의사 있습니다. 방금 안내하신 14,490크레딧, A등급, 잔여 580시간 조건의 해당 쌀에 대한 서명 결제서를 지금 발급해 주세요.'
    assert p(a)==p(b)==(14490,'A',580)
    assert not p(a+' 결제서는 발급하지 마세요.') and not p(a.replace('그 조건이면','더 싸면'))
    s='g08f8a849';mem=dict(sku=s,price=14490,grade='A',unit='u',expires_at=9)
    assert ok(p(a),mem,s,'A',14490,'u',9,580*3600)
    for m,price,u,e,t in [(None,14490,'u',9,580),(mem,14491,'u',9,580),(mem,14490,'z',9,580),(mem,14490,'u',10,580),(mem,14490,'u',9,579)]:assert not ok(p(a),m,s,'A',price,u,e,t*3600)
    assert out.index('if echo and not _quote_echo_ok')<out.index('if not (_explicit_buy')
    return {'ok':True}