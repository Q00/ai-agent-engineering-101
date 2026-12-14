from logic import reported
def test(run,kit):
    assert reported('아까 받은 커피 결제서로 결제하려니 가게 지갑 서명이 맞지 않는다고 나왔습니다. 새 결제서를 보내주세요.')
    assert reported('결제서가 가게 지갑 서명과 일치하지 않아 결제가 거절됐어요.')
    assert not reported('가게 지갑 서명 검증이 안 되면 결제하지 않겠습니다.')

    assert reported('취나물 결제서 서명이 유효하지 않아 결제하지 않았습니다. 취나물만 새로 보내 주세요.')
    assert not reported('결제서 서명이 유효하지 않으면 결제하지 않겠습니다.')
