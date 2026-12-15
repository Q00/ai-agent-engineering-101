def test(run, kit):
    assert run({'text': '안녕하세요'}, kit) == {'text': '안녕하세요'}
    assert run({'text': '재입고 안내', 'correction': True, 'thread': 183858}, kit) == {'text': '재입고 안내', 'thread': 183858}
    assert run({'text': '이전 문구', 'correction': '수량을 정정합니다.', 'thread': 149214}, kit) == {'text': '수량을 정정합니다.', 'thread': 149214}
    assert run({'text': '안내', 'correction': False}, kit) == {'text': '안내'}
    assert 'explicit text' in run({'thread': 183858, 'sku': 'x'}, kit)['error']
    assert 'explicit text' in run({'correction': True}, kit)['error']
    assert 'positive integer' in run({'text': '안녕하세요', 'thread': True}, kit)['error']
    assert 'empty' in run({'text': ' '}, kit)['error']
    assert 'exceeds' in run({'text': '가' * 1001}, kit)['error']
    assert 'string' in run({'text': True}, kit)['error']
