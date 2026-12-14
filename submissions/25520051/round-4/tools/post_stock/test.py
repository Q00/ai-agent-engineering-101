def test(run,kit):
 from pathlib import Path
 s=Path('tools/.deprecated/post_stock@8/logic.py').read_text(encoding='utf-8')
 assert "x['name'][:24]" in s and 'lk=old if old' in s
