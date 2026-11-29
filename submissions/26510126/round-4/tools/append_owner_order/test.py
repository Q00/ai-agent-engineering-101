from pathlib import Path

def test(run, kit):
 Path('test_notes.md').write_text('기존',encoding='utf-8')
 r=run({'text':'지시'},kit)
 assert r['appended']=='지시' and Path('test_notes.md').read_text(encoding='utf-8')=='기존\n지시\n'
