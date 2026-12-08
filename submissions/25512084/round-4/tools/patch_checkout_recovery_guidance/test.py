def test(run,kit):
    try:
        r=run({'mode':'dry_run'},kit)
    except FileNotFoundError:
        from logic import patch,verify,OLD
        fixture="import re as _failure_re\n# CHECKOUT_FAILURE_ROUTE_V2\n_FAILURE=_failure_re.compile(r'결제(?:가|는)?\\s*(?:거절|실패)(?:됐|했습니다)|(?:서명|지갑)[^.!?\\n]{0,18}(?:불일치|"+OLD+" )|정산이 실패했습니다.')\n".replace('실패 )','실패)')+"def _checkout_failure(args):\n q=args['text']\n if _FAILURE.search(q) and '환불 요청' not in q:return {'state':'input_required','reply':'다시 송금하지 마세요'}\ndef run(args,kit):\n return _checkout_failure(args) or _dispatch(args,kit,None)\n"
        n=patch(fixture);assert n!=fixture and patch(n)==n and verify(n)==10
    else:
        assert r['ok'] and not r['applied'] and r['isolated_cases']==10