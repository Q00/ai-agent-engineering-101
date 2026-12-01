from pathlib import Path
def test(run,kit):
 p=Path('test_s51_generalize.py'); p.write_text("re.search(r'다른 과일로 바꾸지',t)"); assert run({},kit)['length']>0