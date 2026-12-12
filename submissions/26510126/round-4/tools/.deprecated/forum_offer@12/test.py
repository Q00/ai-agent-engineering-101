def test(run, kit):
    assert run({'text': '안녕하세요'}, kit) == {'text': '안녕하세요'}
    assert run({'text': '이전 문구', 'correction': '수량을 정정합니다.', 'thread': 149214}, kit) == {'text': '수량을 정정합니다.', 'thread': 149214}
    assert 'error' in run({'text': '안녕하세요', 'thread': True}, kit)
    assert 'error' in run({'text': ' '}, kit)
