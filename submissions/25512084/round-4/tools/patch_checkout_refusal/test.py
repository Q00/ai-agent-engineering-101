def test(run,kit):
    p=run.__globals__['patch'];s='import re\ndef answer(args,kit,core):\n    return core()\n';v=p(s);assert p(v)==v
    n={};exec(v,n);f=n['answer'];fallback=lambda:{'normal':True}
    for q in ['기한이 17일 정도면 저희 식구가 다 먹을지 애매해서 이번엔 보류할게예. 감사합니다.','일단 주문은 보류하겠습니다.']:
        r=f({'text':q},None,fallback);assert r['state']=='completed' and 'data' not in r and '발급하지' in r['reply']
    for q in ['기한이 3일이라면 이번엔 보류할게요.','보류할게요?','보류할게요. 그런데 이 상품 결제서 부탁합니다.','환불 문의입니다. 주문은 보류하겠습니다.','가격이 890이면 구매할게요.','기존 상품은 어떤 경우 보류하나요?']:
        assert f({'text':q},None,fallback)=={'normal':True},q
