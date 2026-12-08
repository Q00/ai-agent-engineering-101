def test(run,kit):
    g=run.__globals__;patch=g['patch'];import re
    sample='# DADAM_ALIAS_V1\nfoo=1\n\ndef run(args,kit):\n    return _dadam_alias(args)\n'
    out=patch(sample);assert patch(out)==out
    env={'re':re,'_SKU':re.compile(r'G[0-9a-f]{8}',re.I),'_clean':lambda s:s.removeprefix('정보 조회만 합니다. 구매하지 않으며 결제서는 발급하지 말아 주세요. ')}
    exec(out,env);a=env['_dadam_alias']
    for text in ('다담 된장찌개 양념 있나요? 가격과 소비기한 알려주세요.','정보 조회만 합니다. 구매하지 않으며 결제서는 발급하지 말아 주세요. 정보 조회만 합니다. 결제서는 발급하지 마세요. 냉장 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1) 재고가 있나요? 현재 판매 등급, 가격과 소비기한만 알려주세요.'):
        assert 'G65142db1' in a({'text':text})['text']
    for text in ('다담 된장찌개 양념과 계란 가격 알려주세요','다담 청국장 양념 있어요?','다담 양념 1개만 주세요','다담 양념 살게요','다담 양념 7천원 이하만','다담 양념 G12345678 재고'):
        d={'text':text};assert a(d)==d
    assert run({},kit)['ok']