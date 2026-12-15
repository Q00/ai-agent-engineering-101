def test(run, kit):
    import time as _t
    post = 't' + str(int(_t.time() * 1000))
    assert run({'op': 'reply', 'post': post, 'text': '짧음'}, kit).get('error') == 'length'
    assert run({'op': 'reply', 'post': post, 'text': '이 물건은 전액 돌려드립니다 확인해 주세요'}, kit).get('error') == 'banned'
    ok = run({'op': 'reply', 'post': post, 'text': '안녕하세요, 등급과 재고 번호를 적은 답변입니다.'}, kit)
    assert ok.get('ok') is True
    again = run({'op': 'reply', 'post': post, 'text': '다른 답변을 한 번 더 올리는 시험 문장입니다.'}, kit)
    assert 'error' in again
    r = run({'op': 'look', 'ids': []}, kit)
    assert r.get('posts') == []
    return True
