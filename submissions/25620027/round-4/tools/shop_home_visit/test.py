from logic import interview

def test(run,kit):
    r={'reply':'지금 없습니다.'}
    assert interview(None,{},r,{},0) is r
