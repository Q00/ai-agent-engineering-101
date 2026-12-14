from logic import named, rules_reply

def test(run, kit):
    assert named('새청무쌀 5kg B등급 17,969원', [])
    assert named('G08f8a849 재고 있어요?', [])
    assert named('무가당 그릭요거트 플레인 400g 재고', [{'name':'그릭요거트 플레인 400g'}])
    assert not named('저녁에 먹을 거 있나요?', [])
    for state in ('timeout','invalid_output','daily_cap'):
        args={'text':'현재 재고','_r4_ai_understanding':True}
        assert rules_reply(args,(state,[],{},'B',{'never_c':True}),lambda v:v)=={'text':'현재 재고'}
