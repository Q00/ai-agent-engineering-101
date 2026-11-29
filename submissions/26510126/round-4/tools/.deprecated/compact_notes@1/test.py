from pathlib import Path

def test(run, kit):
    Path('test_notes.md').write_text('기존 기록',encoding='utf-8')
    r=run({},kit)
    assert r['verified'] and r['chars']<=3000
    s=Path('test_notes.md').read_text(encoding='utf-8')
    assert all(x in s for x in ['O-16','O-17','12:10','25줄 중 틀림 15','다음 한 걸음','주인 규칙'])
