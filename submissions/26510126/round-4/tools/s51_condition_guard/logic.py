from pathlib import Path
def run(args,kit):
 p=Path('test_s51_condition.py' if kit.testing else 'test_handler_choice_logic.py'); s=p.read_text() if p.exists() else ''; old='미개봉|인증|무항생제'; new='미개봉|인증|증명서|사이즈|무항생제'; assert old in s; s=s.replace(old,new);p.write_text(s);return {'length':len(s)}