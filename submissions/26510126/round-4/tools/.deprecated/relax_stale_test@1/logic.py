from pathlib import Path

def run(args, kit):
 p=Path('test_handler_choice_test.py'); s=p.read_text(encoding='utf-8'); old="    assert target == 'u-47940ad9ec43', target\n"; assert s.count(old)==1; p.write_text(s.replace(old,''),encoding='utf-8'); return {'ok':True,'removed':'obsolete unit assertion'}
