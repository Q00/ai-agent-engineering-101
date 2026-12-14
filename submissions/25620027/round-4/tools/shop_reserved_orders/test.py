from logic import without_promise
def test(run,kit):
    info='다음 공급 창 03:42 (한국시간)'
    unknown='다음 공급 창 시각은 아직 확인되지 않았습니다.'
    promised='다음 공급 창 03:42 (한국시간)에 입고하겠습니다.'
    assert without_promise(info,True)==info
    assert without_promise(unknown,True)==unknown
    assert without_promise(info)==''
    assert without_promise(promised,True)==''
    assert without_promise('다음 공급 창 25:65 (한국시간)',True)==''
