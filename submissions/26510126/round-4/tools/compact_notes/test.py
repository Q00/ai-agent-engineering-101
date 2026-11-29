from pathlib import Path

def test(run, kit):
 Path('test_notes.md').write_text('기존 기록',encoding='utf-8')
 assert run({},kit)['chars']==5
 s='O-18 O-19 v74 v79 다음'
 assert run({'text':s},kit)['text']==s
 assert 'error' in run({'text':'부족'},kit)
