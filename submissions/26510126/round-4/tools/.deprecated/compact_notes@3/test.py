from pathlib import Path

def test(run, kit):
    Path('test_notes.md').write_text('기존 기록', encoding='utf-8')
    r = run({}, kit)
    assert r['chars'] == 5 and r['verified']
    s = '열린 지시 O-25(20:10)\n다음 도매 창 1795948916~1795949096\n현재 customer_handler v93, 결제서 9건\n다음: O-24 사후 검증 및 고객·카드 점검'
    assert run({'text':s}, kit)['text'] == s
    assert 'error' in run({'text':'가'*2501}, kit)
    assert run({'text':'간결한 최신 메모'}, kit)['verified']
