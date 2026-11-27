def test(run, kit):
    r = run({'_fs': '장보기 목록:\n- 우유\n- 계란'}, kit)
    assert '\n' in r['text']
    r = run({'_fs': '신선한 걸로 우유'}, kit)
    assert '우유' in r['text']
    assert run({'_nc': '우유 C등급 빼고'}, kit)['nc']
    assert run({'_pe': '0x' + 'a' * 64}, kit)['pe']
