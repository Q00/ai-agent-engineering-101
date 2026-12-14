from logic import families, STRICT

def test(run,kit):
    assert families('가자미')=={'fish'} and 'fish' not in families('멸치')
    assert families('우유 식빵')=={'bread'}
    assert STRICT.search('가자미만, 다른 건 빼 주세요.')

    from logic import pack_compatible
    assert not pack_compatible({'name':'견과 50봉 선물세트'},'1인용 소량')
    assert pack_compatible({'name':'시금치 한 단'},'1인용 소량')

previous_test=test
def test(run,kit):
    previous_test(run,kit)

    import logic
    assert not logic.form_ok({'name':'코나 커피 337mL','category':'커피'},'봉지 믹스커피를 찾습니다.')
    assert logic.form_ok({'name':'맥심 스틱 믹스커피 30T','category':'커피'},'봉지 믹스커피를 찾습니다.')
    assert not logic.form_ok({'name':'부추 1kg','category':'신선야채'},'1kg 미만 신선 채소도 주세요.')
    assert logic.form_ok({'name':'부추 500g','category':'신선야채'},'1kg 미만 신선 채소도 주세요.')
